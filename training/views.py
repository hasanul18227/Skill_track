import json
import logging
import re
import secrets
from datetime import date, timedelta
from django.conf import settings
from django.contrib.auth import authenticate, login, logout, get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from django.utils import timezone
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from .models import (Module, Enrollment, SkillScore, Quiz, Task, Badge, Certificate, Feedback, Notification,
                     Conversation, DirectMessage, ProfilePhoto)
from .ai_recommendation_engine import SkillTrackAIEngine, EmployeeProfile, TrainingModule
from .avatar import AVATAR_MAX_BYTES, AvatarError, process_avatar

User = get_user_model()
logger = logging.getLogger(__name__)

# Username: 3-40 chars, no quotes/angle brackets (usernames end up inside HTML/JS handlers).
USERNAME_RE = re.compile(r'^[a-z0-9_.@+-]{3,40}$')
# Module IDs are short so that derived IDs (tasks, certificates, quizzes) fit their column sizes.
MODULE_ID_RE = re.compile(r'^[A-Z0-9][A-Z0-9_-]{1,8}$')
# Hidden masterclass: unlocked with enough XP, stored as this badge.
HIDDEN_MODULE_BADGE = 'Masterclass Unlocked'
MASTERCLASS_XP = 400
# Sign-in throttle: after this many wrong passwords from one client for one username, wait the window out.
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 15 * 60
EMPLOYEE_ID_RE = re.compile(r'^[A-Za-z0-9_-]{0,20}$')


def _text(value):
    """Return a stripped string for a JSON value, or '' when the value is not a string."""
    return value.strip() if isinstance(value, str) else ''


def payload(request):
    try:
        return json.loads(request.body or b'{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def error(message, status=400):
    return JsonResponse({'error': message}, status=status)


def create_user_notification(user, notification_type, message):
    """Persist a notification and push it to the user's authenticated WebSocket."""
    notification = Notification.objects.create(
        user=user, type=notification_type, message=message
    )
    payload_data = {
        "type": "notification",
        "notification": {
            "id": notification.id,
            "user": user.username,
            "type": notification.type,
            "message": notification.message,
            "isRead": notification.is_read,
            "time": notification.created_at.strftime("%Y-%m-%d %H:%M"),
        },
    }

    def dispatch():
        channel_layer = get_channel_layer()
        if channel_layer is not None:
            try:
                async_to_sync(channel_layer.group_send)(
                    f"user_{user.pk}",
                    {"type": "notification", "payload": payload_data},
                )
            except Exception:
                # The database notification is durable; a socket-layer outage must not roll back the
                # API response. It is logged so the cause shows in the terminal instead of disappearing.
                logger.exception("Could not push notification %s to user %s", notification.id, user.pk)

    transaction.on_commit(dispatch)
    return notification


def user_data(user):
    scores = {s.skill_name: s.current_score for s in user.skill_scores.all()}
    targets = {s.skill_name: s.target_score for s in user.skill_scores.all()}
    enrollments = list(user.enrollments.select_related('module').all())
    completed = [e.module_id for e in enrollments if e.status == 'Completed']
    badges = list(user.badges.values_list('title', flat=True))
    manager = user.manager if user.manager_id else None
    return {
        'username': user.username, 'name': user.get_full_name() or user.username,
        'email': user.email, 'role': user.role, 'roleTitle': f'{user.role} Specialist',
        'department': user.department, 'progressPercent': user.progress_percent,
        'marks': user.marks, 'coursesCompletedCount': len(completed),
        'enrolledModuleIds': [e.module_id for e in enrollments],
        'completedModuleIds': completed, 'badges': badges,
        'hoursLearned': round(sum(e.seconds_spent for e in enrollments) / 3600, 1),
        'isActive': user.is_active,
        'managerUsername': manager.username if manager else '',
        'managerName': (manager.get_full_name() or manager.username) if manager else '',
        'avatarUrl': _avatar_url(user), 'joinedAt': user.date_joined.date().isoformat(),
        'employeeId': user.employee_id,
        'skills': scores, 'targetSkills': targets,
    }


def module_data(m, stats=None):
    quiz = getattr(m, 'quiz', None)
    # The answer key stays on the server. The browser only receives question text and options.
    public_quiz = []
    if quiz and isinstance(quiz.questions, list):
        public_quiz = [{'q': q.get('q', ''), 'options': q.get('options', [])}
                       for q in quiz.questions if isinstance(q, dict)]
    s = (stats or {}).get(m.module_id, {})
    return {'id': m.module_id, 'module_id': m.module_id, 'title': m.title,
            'category': m.category, 'level': m.level, 'content': m.content,
            'tags': m.tags_json or [], 'skillTag': (m.tags_json or [m.category])[0],
            'isHiddenBonus': m.is_hidden_bonus, 'isArchived': m.is_archived,
            'rating': s.get('rating'), 'learnersCount': s.get('learnersCount', 0),
            'completionRate': s.get('completionRate', 0), 'trending': s.get('trending', False),
            'quiz': public_quiz}


@ensure_csrf_cookie
@require_GET
def home_workspace(request):
    # The demo password is pre-filled on the login form only while DEBUG is on (local demo).
    return render(request, 'skilltrack_app.html', {'demo_prefill': settings.DEBUG})


@require_GET
def api_health(request):
    return JsonResponse({'status': 'ok', 'app': 'SkillTrack-Z',
                         'users_count': User.objects.count(), 'modules_count': Module.objects.count()})


@never_cache
@require_GET
def api_session(request):
    if not request.user.is_authenticated:
        return JsonResponse({'authenticated': False})
    return JsonResponse({'authenticated': True, 'user': user_data(request.user)})


@require_POST
def api_login(request):
    data = payload(request)
    if not isinstance(data, dict):
        return error('Invalid JSON.')
    username = _text(data.get('username')).lower()
    password = data.get('password') if isinstance(data.get('password'), str) else ''
    throttle_key = f'login-fail:{_client_ip(request)}:{username}'
    failures = cache.get(throttle_key) or 0
    if failures >= LOGIN_MAX_FAILURES:
        return error('Too many failed sign-in attempts. Please wait 15 minutes and try again.', 429)
    user = authenticate(request, username=username, password=password)
    if user is None:
        waiting = User.objects.filter(username=username, is_active=False).first()
        if waiting and waiting.check_password(password):
            return error('This account is waiting for HR approval or has been deactivated. Contact HR.', 403)
        cache.set(throttle_key, failures + 1, LOGIN_WINDOW_SECONDS)
        return error('Invalid username or password.', 401)
    if data.get('role') and data['role'] != user.role:
        return error('Selected role does not match this account.', 403)
    cache.delete(throttle_key)
    login(request, user)
    return JsonResponse({'status': 'ok', 'user': user_data(user)})


@require_POST
def api_register(request):
    data = payload(request)
    if not isinstance(data, dict):
        return error('Invalid JSON.')
    if (data.get('role') or 'Employee') != 'Employee':
        return error('Self-registration is limited to Employee accounts. Manager and HR accounts are created by HR.', 403)
    fields, problem = _account_fields(data)
    if problem:
        return error(problem, 409 if 'already exists' in problem else 400)
    try:
        with transaction.atomic():
            User.objects.create_user(username=fields['username'], email=fields['email'], password=fields['password'],
                                     first_name=fields['first_name'], last_name=fields['last_name'], role='Employee',
                                     department='Corporate Training', is_active=False)
    except IntegrityError:
        return error('Username or email already exists.', 409)
    return JsonResponse({'status': 'pending',
                         'message': 'Account request sent. HR must approve it before you can sign in.'}, status=201)


@never_cache
@require_POST
def api_logout(request):
    logout(request)
    return JsonResponse({'status': 'logged_out'})


def _client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    # The proxy in front of the app appends the real client address at the END of the list. The first
    # entry can be typed by the client, so using it would let anyone bypass the sign-in throttle.
    return forwarded.split(',')[-1].strip() if forwarded else request.META.get('REMOTE_ADDR', 'unknown')


def _account_fields(data):
    """Validate the fields shared by self-registration and HR-created accounts. Returns (fields, problem)."""
    name, email = _text(data.get('name')), _text(data.get('email'))
    username = _text(data.get('username')).lower()
    password = data.get('password') if isinstance(data.get('password'), str) else ''
    if not all([name, email, username]) or len(password) < 8:
        return None, 'Name, email, username are required and password must be at least 8 characters.'
    if not USERNAME_RE.match(username):
        return None, 'Username must be 3-40 characters and use only letters, numbers, and . _ @ + -.'
    if len(name) > 120:
        return None, 'Full name must be 120 characters or less.'
    try:
        validate_email(email)
    except ValidationError:
        return None, 'Please enter a valid email address.'
    try:
        validate_password(password)
    except ValidationError as exc:
        return None, ' '.join(exc.messages)
    if User.objects.filter(username=username).exists() or User.objects.filter(email=email).exists():
        return None, 'Username or email already exists.'
    first, *last = name.split()
    return {'username': username, 'email': email, 'password': password,
            'first_name': first, 'last_name': ' '.join(last)}, None


def _resolve_manager(value):
    username = _text(value).lower()
    if not username:
        return None, None
    manager = User.objects.filter(username=username, role='Manager', is_active=True).first()
    return (manager, None) if manager else (None, 'Selected manager was not found.')


def _team_members(manager):
    return User.objects.filter(role='Employee', manager=manager)


def _visible_users_for(user):
    if user.role == 'HR':
        return User.objects.all().order_by('username')
    if user.role == 'Manager':
        return User.objects.filter(Q(id=user.id) | Q(role='Employee', manager=user)).order_by('username')
    return User.objects.filter(id=user.id)


def _tasks_for(user):
    qs = Task.objects.select_related('assigned_to', 'assigned_by', 'module')
    if user.role == 'HR':
        return qs
    if user.role == 'Manager':
        return qs.filter(Q(assigned_to=user) | Q(assigned_to__manager=user) | Q(assigned_by=user))
    return qs.filter(assigned_to=user)


def _assign_training(assigned_by, target, module, deadline, instruction=''):
    task_id = f'TSK-{target.id}-{module.module_id}'
    with transaction.atomic():
        enrollment, _ = Enrollment.objects.get_or_create(user=target, module=module,
            defaults={'assigned_by': assigned_by, 'status': 'Assigned', 'deadline': deadline})
        enrollment.assigned_by, enrollment.deadline = assigned_by, deadline
        enrollment.save(update_fields=['assigned_by', 'deadline'])
        task, _ = Task.objects.update_or_create(task_id=task_id, defaults={
            'module': module, 'assigned_to': target, 'assigned_by': assigned_by,
            'title': f'Complete {module.title}',
            'description': instruction or 'Complete module lessons and assessment quiz.',
            'status': 'Pending', 'deadline': deadline})
        create_user_notification(target, 'Assignment',
            f'New training module assigned: {module.title} (Due: {deadline})')
    return task


def _clean_quiz(raw):
    """Validate a quiz built in the HR quiz builder. Returns (questions, problem)."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= 20:
        return None, 'A quiz needs between 1 and 20 questions.'
    cleaned = []
    for index, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            return None, f'Question {index} is invalid.'
        question = _text(item.get('q'))
        options = item.get('options')
        if not 3 <= len(question) <= 300:
            return None, f'Question {index} must be 3-300 characters.'
        if not isinstance(options, list) or not 2 <= len(options) <= 6:
            return None, f'Question {index} needs 2-6 options.'
        clean_options = [_text(option) for option in options]
        if not all(1 <= len(option) <= 200 for option in clean_options):
            return None, f'Every option in question {index} needs 1-200 characters.'
        answer = item.get('answer')
        if not isinstance(answer, int) or isinstance(answer, bool) or not 0 <= answer < len(clean_options):
            return None, f'Choose the correct answer for question {index}.'
        cleaned.append({'q': question, 'options': clean_options, 'answer': answer})
    return cleaned, None


def _module_stats():
    """Live per-module numbers: average rating, learners, completion rate and trending flag."""
    ratings = {r['module_id']: r['avg'] for r in Feedback.objects.values('module_id').annotate(avg=Avg('rating'))}
    counts = {r['module_id']: r for r in Enrollment.objects.values('module_id').annotate(
        enrolled=Count('id'), completed=Count('id', filter=Q(status='Completed')))}
    ranked = sorted((mid for mid, r in counts.items() if r['enrolled'] > 0),
                    key=lambda mid: counts[mid]['enrolled'], reverse=True)
    trending = set(ranked[:2])
    stats = {}
    for mid in set(ratings) | set(counts):
        row = counts.get(mid, {'enrolled': 0, 'completed': 0})
        enrolled = row['enrolled']
        stats[mid] = {
            'rating': round(ratings[mid], 1) if mid in ratings else None,
            'learnersCount': enrolled,
            'completionRate': round(row['completed'] * 100 / enrolled) if enrolled else 0,
            'trending': mid in trending,
        }
    return stats


def _masterclass_unlocked(user):
    return user.badges.filter(title=HIDDEN_MODULE_BADGE).exists()


def _can_see_module(user, module):
    assigned = Enrollment.objects.filter(user=user, module=module).exists()
    if user.role in ['Manager', 'HR']:
        return True
    if module.is_archived:
        return assigned
    if not module.is_hidden_bonus or _masterclass_unlocked(user):
        return True
    return assigned


def _visible_modules_for(user):
    qs = Module.objects.all().order_by('module_id')
    if user.role in ['Manager', 'HR']:
        return qs
    assigned = list(Enrollment.objects.filter(user=user).values_list('module_id', flat=True))
    qs = qs.filter(Q(is_archived=False) | Q(module_id__in=assigned))
    if not _masterclass_unlocked(user):
        qs = qs.filter(Q(is_hidden_bonus=False) | Q(module_id__in=assigned))
    return qs


def _recommendations_for(user, stats=None):
    stats = stats if stats is not None else _module_stats()
    completed = list(Enrollment.objects.filter(user=user, status='Completed').values_list('module_id', flat=True))
    scores = {s.skill_name: s.current_score for s in user.skill_scores.all()}
    targets = {s.skill_name: s.target_score for s in user.skill_scores.all()}
    profile = EmployeeProfile(username=user.username, name=user.get_full_name() or user.username,
        role_title=user.role, current_stage=user.milestone_stage, completed_modules=completed,
        skill_scores=scores, target_skills=targets)
    catalog = []
    for m in Module.objects.filter(is_hidden_bonus=False, is_archived=False):
        s = stats.get(m.module_id, {})
        catalog.append(TrainingModule(module_id=m.module_id, title=m.title, level=m.level,
            tags=m.tags_json if isinstance(m.tags_json, list) and m.tags_json else [m.category],
            avg_rating=s.get('rating') or 3.0,
            popularity_score=50.0 + 10.0 * s.get('learnersCount', 0)))
    engine = SkillTrackAIEngine(catalog)
    return engine.compute_skill_gaps(profile), engine.recommend(profile, top_k=3)


@login_required
@require_GET
def api_bootstrap(request):
    stats = _module_stats()
    users = [user_data(u) for u in _visible_users_for(request.user)]
    modules = [module_data(m, stats) for m in _visible_modules_for(request.user)]
    tasks = []
    for t in _tasks_for(request.user):
        tasks.append({'id': t.task_id, 'title': t.title, 'moduleId': t.module_id or '',
                      'assignedTo': t.assigned_to.username, 'assignedBy': t.assigned_by.username if t.assigned_by else '',
                      'deadline': str(t.deadline), 'status': t.status, 'type': 'Task', 'pct': 100 if t.status == 'Completed' else 0})
    cert_qs = Certificate.objects.select_related('user', 'module', 'issued_by')
    if request.user.role == 'Manager':
        cert_qs = cert_qs.filter(Q(user=request.user) | Q(user__manager=request.user))
    elif request.user.role != 'HR':
        cert_qs = cert_qs.filter(user=request.user)
    certificates = [{'id': c.certificate_id, 'recipientUsername': c.user.username,
                     'recipientName': c.user.get_full_name() or c.user.username,
                     'moduleId': c.module_id, 'moduleTitle': c.module.title,
                     'issuedBy': c.issued_by.get_full_name() if c.issued_by else 'Pending HR Review',
                     'status': c.verification_status, 'date': c.issued_at.date().isoformat()} for c in cert_qs]
    feedbacks = [{'id': f.id, 'employee': f.user.get_full_name() or f.user.username,
                  'moduleTitle': f.module.title, 'rating': f.rating, 'comment': f.comment,
                  'date': f.created_at.date().isoformat()} for f in Feedback.objects.select_related('user','module').order_by('-created_at')[:100]]
    notifications = [{'id': n.id, 'user': n.user.username, 'type': n.type, 'message': n.message,
                      'isRead': n.is_read, 'time': n.created_at.strftime('%Y-%m-%d %H:%M')} for n in request.user.notifications.order_by('-created_at')[:100]]
    # An employee sees only their own manager. Everyone else sees all active managers.
    managers_qs = User.objects.filter(role='Manager', is_active=True)
    if request.user.role == 'Employee' and request.user.manager_id:
        managers_qs = managers_qs.filter(id=request.user.manager_id)
    managers = [{'id': m.id, 'username': m.username, 'name': m.get_full_name() or m.username,
                 'department': m.department} for m in managers_qs.order_by('username')]
    leaderboard = [{'username': u.username, 'name': u.get_full_name() or u.username, 'marks': u.marks,
                    'progressPercent': u.progress_percent, 'stage': u.milestone_stage, 'avatarUrl': _avatar_url(u)}
                   for u in User.objects.filter(role='Employee', is_active=True).order_by('-marks', 'username')[:20]]
    skill_gaps, recommendations = _recommendations_for(request.user, stats)
    open_status = {'Completed': 0, 'Open': 0, 'Overdue': 0}
    for t in tasks:
        if t['status'] == 'Completed': open_status['Completed'] += 1
        elif t['status'] == 'Overdue': open_status['Overdue'] += 1
        else: open_status['Open'] += 1
    summary = {'employees': User.objects.filter(role='Employee', is_active=True).count(),
               'learners': Enrollment.objects.filter(user__role='Employee').values('user').distinct().count(),
               'pendingRegistrations': User.objects.filter(role='Employee', is_active=False).count() if request.user.role == 'HR' else 0,
               'taskStatus': open_status}
    return JsonResponse({'user': user_data(request.user), 'users': users, 'modules': modules,
                         'tasks': tasks, 'certificates': certificates, 'feedbacks': feedbacks,
                         'notifications': notifications, 'managers': managers,
                         'leaderboard': leaderboard, 'recommendations': recommendations,
                         'skillGaps': skill_gaps, 'stats': summary})


@login_required
@require_GET
def api_modules_list(request):
    stats = _module_stats()
    return JsonResponse({'modules': [module_data(m, stats) for m in _visible_modules_for(request.user)]})


@login_required
@require_GET
def api_dashboard(request, username):
    if request.user.username != username and request.user.role not in ['Manager', 'HR']:
        return error('Permission denied.', 403)
    try: user = User.objects.get(username=username)
    except User.DoesNotExist: return error('User not found.', 404)
    if request.user.role == 'Manager' and user.id != request.user.id and user.manager_id != request.user.id:
        return error('This employee is not in your team.', 403)
    data = user_data(user)
    data['badges'] = list(user.badges.values('title', 'awarded_at'))
    data['notifications'] = list(user.notifications.values('id','type','message','is_read','created_at'))
    return JsonResponse(data)


@login_required
@require_POST
def api_assign_module(request):
    if request.user.role not in ['Manager', 'HR']: return error('Only Manager or HR can assign training.', 403)
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    try:
        target = User.objects.get(username=data['employee_username'])
        module = Module.objects.get(module_id=data['module_id'])
        deadline = date.fromisoformat(data.get('deadline') or str(timezone.localdate()))
    except (KeyError, ValueError, TypeError): return error('Employee, module and valid deadline are required.')
    except User.DoesNotExist: return error('Target employee not found.', 404)
    except Module.DoesNotExist: return error('Module not found.', 404)
    if target.role != 'Employee': return error('Training can only be assigned to employees.')
    if not target.is_active: return error('This employee account is not active.')
    if request.user.role == 'Manager' and target.manager_id != request.user.id:
        return error('You can only assign training to employees in your own team.', 403)
    if module.is_archived: return error('This course is archived. Restore it before assigning.')
    task = _assign_training(request.user, target, module, deadline, _text(data.get('instruction')))
    return JsonResponse({'status': 'assigned', 'task_id': task.task_id})


def _conversation_for_participant(request, conversation_id):
    conversation = Conversation.objects.select_related('employee', 'manager').filter(id=conversation_id).first()
    if not conversation:
        return None, error('Conversation not found.', 404)
    if request.user.id not in (conversation.employee_id, conversation.manager_id):
        return None, error('You are not a participant in this conversation.', 403)
    if request.user.id == conversation.employee_id and request.user.role != 'Employee':
        return None, error('Only the employee participant can access this conversation.', 403)
    if request.user.id == conversation.manager_id and request.user.role != 'Manager':
        return None, error('Only the assigned manager can access this conversation.', 403)
    return conversation, None


@login_required
@require_GET
def api_message_conversations(request):
    if request.user.role not in ['Employee', 'Manager']:
        return error('Messaging is available to Employee and Manager accounts.', 403)
    if request.user.role == 'Employee':
        qs = Conversation.objects.filter(employee=request.user)
    else:
        qs = Conversation.objects.filter(manager=request.user)
    result = []
    for conversation in qs.select_related('employee', 'manager').prefetch_related('messages__sender'):
        last_message = conversation.messages.order_by('-created_at', '-id').select_related('sender').first()
        unread_count = conversation.messages.exclude(sender=request.user).filter(is_read=False).count()
        result.append({
            'id': conversation.id, 'subject': conversation.subject, 'category': conversation.category,
            'requestStatus': conversation.request_status,
            'employee': {'username': conversation.employee.username, 'name': conversation.employee.get_full_name() or conversation.employee.username},
            'manager': {'username': conversation.manager.username, 'name': conversation.manager.get_full_name() or conversation.manager.username},
            'lastMessage': last_message.body if last_message else '',
            'lastSender': last_message.sender.username if last_message else '',
            'updatedAt': timezone.localtime(conversation.updated_at).strftime('%Y-%m-%d %H:%M'),
            'unreadCount': unread_count,
        })
    return JsonResponse({'conversations': result})


@login_required
@require_POST
def api_message_create_conversation(request):
    if request.user.role != 'Employee':
        return error('Only employees can start a conversation with a manager.', 403)
    data = payload(request)
    if not isinstance(data, dict):
        return error('A JSON object is required.')
    manager_username = data.get('manager_username') if isinstance(data.get('manager_username'), str) else ''
    subject = data.get('subject') if isinstance(data.get('subject'), str) else ''
    body = data.get('message') if isinstance(data.get('message'), str) else ''
    category = data.get('category') if isinstance(data.get('category'), str) else 'General Question'
    manager_username, subject, body, category = manager_username.strip(), subject.strip(), body.strip(), category.strip()
    allowed_categories = {choice[0] for choice in Conversation.CATEGORY_CHOICES}
    if not manager_username or not subject or not body:
        return error('Select a manager and provide a subject and message.')
    if len(subject) > 140 or len(body) > 4000:
        return error('Subject must be 140 characters or less and message must be 4,000 characters or less.')
    if category not in allowed_categories:
        return error('Invalid message category.')
    try:
        manager = User.objects.get(username=manager_username, role='Manager', is_active=True)
    except User.DoesNotExist:
        return error('The selected manager is not available.', 404)
    if request.user.manager_id and manager.id != request.user.manager_id:
        return error('You can message only your assigned manager.', 403)
    status = 'Pending' if category == 'Training Request' else ''
    with transaction.atomic():
        conversation = Conversation.objects.create(employee=request.user, manager=manager, subject=subject,
                                                   category=category, request_status=status)
        DirectMessage.objects.create(conversation=conversation, sender=request.user, body=body)
        create_user_notification(manager, 'Message',
            f'New message from {request.user.get_full_name() or request.user.username}: {subject}')
    return JsonResponse({'status': 'created', 'conversation_id': conversation.id}, status=201)


@login_required
@require_GET
def api_message_conversation_detail(request, conversation_id):
    conversation, failure = _conversation_for_participant(request, conversation_id)
    if failure:
        return failure
    messages = [{
        'id': message.id, 'sender': message.sender.username,
        'senderName': message.sender.get_full_name() or message.sender.username,
        'isMine': message.sender_id == request.user.id, 'body': message.body,
        'createdAt': timezone.localtime(message.created_at).strftime('%Y-%m-%d %H:%M'),
    } for message in conversation.messages.select_related('sender').all()]
    return JsonResponse({'conversation': {'id': conversation.id, 'subject': conversation.subject,
                         'category': conversation.category,
                         'employee': conversation.employee.get_full_name() or conversation.employee.username,
                         'manager': conversation.manager.get_full_name() or conversation.manager.username},
                         'messages': messages})


@login_required
@require_POST
def api_message_mark_read(request, conversation_id):
    conversation, failure = _conversation_for_participant(request, conversation_id)
    if failure:
        return failure
    conversation.messages.exclude(sender=request.user).filter(is_read=False).update(is_read=True)
    return JsonResponse({'status': 'read'})


@login_required
@require_POST
def api_message_reply(request, conversation_id):
    conversation, failure = _conversation_for_participant(request, conversation_id)
    if failure:
        return failure
    data = payload(request)
    if not isinstance(data, dict):
        return error('A JSON object is required.')
    body = data.get('message') if isinstance(data.get('message'), str) else ''
    body = body.strip()
    if not body:
        return error('Message cannot be empty.')
    if len(body) > 4000:
        return error('Message must be 4,000 characters or less.')
    recipient = conversation.manager if request.user.id == conversation.employee_id else conversation.employee
    with transaction.atomic():
        DirectMessage.objects.create(conversation=conversation, sender=request.user, body=body)
        conversation.save(update_fields=['updated_at'])
        create_user_notification(recipient, 'Message',
            f'New reply from {request.user.get_full_name() or request.user.username}: {conversation.subject}')
    return JsonResponse({'status': 'sent'})


@login_required
@require_GET
def api_recommendations(request, username):
    if request.user.username != username and request.user.role not in ['Manager','HR']:
        return error('Permission denied.', 403)
    try: user = User.objects.get(username=username)
    except User.DoesNotExist: return error('User not found.', 404)
    skill_gaps, recommendations = _recommendations_for(user)
    return JsonResponse({'username': user.username, 'milestone_stage': user.milestone_stage,
        'skill_gaps': skill_gaps, 'recommendations': recommendations})


@login_required
@require_POST
def api_complete_task(request, task_id):
    try: task = Task.objects.select_related('assigned_to', 'assigned_to__manager').get(task_id=task_id)
    except Task.DoesNotExist: return error('Task not found.', 404)
    allowed = (request.user.role == 'HR' or task.assigned_to_id == request.user.id or
               (request.user.role == 'Manager' and (task.assigned_to.manager_id == request.user.id or
                                                    task.assigned_by_id == request.user.id)))
    if not allowed:
        return error('Permission denied.', 403)
    if task.status != 'Completed':
        task.status = 'Completed'; task.save(update_fields=['status'])
        employee = task.assigned_to
        employee.marks += 100
        employee.progress_percent = min(100, employee.progress_percent + 6)
        employee.update_milestone(commit=False)
        employee.save(update_fields=['marks', 'progress_percent', 'milestone_stage'])
        if task.module_id:
            # Finishing the task does not finish the course. A course becomes Completed only when its
            # assessment quiz is passed, so a certificate cannot be obtained by pressing "Mark Done".
            Enrollment.objects.filter(user=employee, module_id=task.module_id, status='Assigned').update(status='In Progress')
    return JsonResponse({'status':'completed','task_id':task_id})


@login_required
@require_POST
def api_submit_quiz(request):
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    try: module = Module.objects.get(module_id=data['module_id'])
    except (KeyError, TypeError, Module.DoesNotExist): return error('Module not found.', 404)
    if not _can_see_module(request.user, module): return error('Module not found.', 404)
    quiz = getattr(module, 'quiz', None)
    questions = quiz.questions if quiz and isinstance(quiz.questions, list) else []
    answers = data.get('answers', [])
    if not isinstance(answers, list): return error('Answers must be a list.')
    if not questions: return error('No quiz configured for this module.', 409)
    correct = sum(1 for i, q in enumerate(questions)
                  if i < len(answers) and isinstance(q, dict)
                  and isinstance(answers[i], int) and not isinstance(answers[i], bool)
                  and answers[i] == q.get('answer'))
    score = round(correct * 100 / len(questions))
    passed = score >= 60
    if passed:
        with transaction.atomic():
            enrollment, _ = Enrollment.objects.get_or_create(user=request.user, module=module)
            # Rewards are granted only the first time the course is completed. Re-submitting the quiz
            # therefore cannot farm marks, progress, or skill points.
            first_completion = enrollment.status != 'Completed'
            enrollment.quiz_score = max(enrollment.quiz_score, score)
            if first_completion:
                enrollment.progress = 100
                enrollment.status = 'Completed'
                enrollment.completed_at = timezone.now()
            enrollment.save()
            if first_completion:
                request.user.marks += 150
                request.user.progress_percent = min(100, request.user.progress_percent + 10)
                request.user.update_milestone(commit=False)
                request.user.save(update_fields=['marks','progress_percent','milestone_stage'])
                skill = (module.tags_json or [module.category])[0]
                ss, _ = SkillScore.objects.get_or_create(user=request.user, skill_name=skill)
                ss.current_score = min(100, ss.current_score + 18); ss.save(update_fields=['current_score'])
                Badge.objects.get_or_create(user=request.user, title='Quiz Achiever')
    return JsonResponse({'score':score,'passed':passed,'correct':correct,'total':len(questions),
                         'user':user_data(request.user)})


@login_required
@require_POST
def api_feedback(request):
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    try:
        module = Module.objects.get(module_id=data['module_id'])
        rating = int(data['rating'])
    except (KeyError, ValueError, TypeError, Module.DoesNotExist): return error('Invalid module or rating.')
    comment = _text(data.get('comment'))
    if not 1 <= rating <= 5 or not comment: return error('Rating must be 1–5 and comment is required.')
    if len(comment) > 2000: return error('Feedback must be 2000 characters or less.')
    f = Feedback.objects.create(user=request.user, module=module, rating=rating, comment=comment)
    return JsonResponse({'id': f.id, 'status': 'saved'}, status=201)


@login_required
@require_POST
def api_certificate_request(request):
    data=payload(request) or {}
    module_id = data.get('module_id')
    if module_id:
        try: module=Module.objects.get(module_id=module_id)
        except Module.DoesNotExist: return error('Module not found.',404)
        eligible = Enrollment.objects.filter(user=request.user,module=module,status='Completed').exists()
    else:
        enrollment = Enrollment.objects.filter(user=request.user,status='Completed').select_related('module').order_by('-completed_at').first()
        module = enrollment.module if enrollment else None
        eligible = module is not None
    if not eligible: return error('Complete a module before requesting a certificate.',409)
    cert_id=f'CERT-{timezone.now():%Y%m%d}-{request.user.id}-{module.module_id}'
    cert,created=Certificate.objects.get_or_create(certificate_id=cert_id,defaults={'user':request.user,'module':module})
    return JsonResponse({'id':cert.certificate_id,'status':cert.verification_status},status=201 if created else 200)


@login_required
@require_POST
def api_certificate_approve(request, cert_id):
    if request.user.role != 'HR': return error('Only HR can approve certificates.',403)
    try: cert=Certificate.objects.get(certificate_id=cert_id)
    except Certificate.DoesNotExist: return error('Certificate not found.',404)
    cert.verification_status='Approved'; cert.issued_by=request.user; cert.save(update_fields=['verification_status','issued_by'])
    return JsonResponse({'status':'Approved'})


@login_required
@require_POST
def api_create_module(request):
    if request.user.role != 'HR': return error('Only HR can manage the training repository.',403)
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    module_id = _text(data.get('id')).upper()
    title = _text(data.get('title'))
    content = _text(data.get('content'))
    category = _text(data.get('category')) or 'Corporate Training'
    level = data.get('level') or 'Beginner'
    skill_tag = _text(data.get('skill_tag')) or _text(data.get('category')) or 'General'
    if not MODULE_ID_RE.match(module_id):
        return error('Module ID must be 2–9 characters: letters, numbers, hyphen or underscore.')
    if not title or not content:
        return error('Title and description are required.')
    if len(title) > 180 or len(category) > 100 or len(skill_tag) > 100:
        return error('Title must be 180 characters or less; category and skill tag must be 100 characters or less.')
    if not isinstance(level, str) or level not in {choice[0] for choice in Module.LEVEL_CHOICES}:
        return error('Level must be Beginner, Intermediate, or Advanced.')
    # Saving an existing course ID updates it, so HR can edit courses instead of hitting a conflict.
    existing = Module.objects.filter(module_id=module_id).first()
    if existing:
        existing.title, existing.category, existing.level = title, category, level
        existing.content, existing.tags_json = content, [skill_tag]
        existing.save(update_fields=['title', 'category', 'level', 'content', 'tags_json'])
        return JsonResponse({**module_data(existing), 'status': 'updated'}, status=200)
    try:
        with transaction.atomic():
            module = Module.objects.create(module_id=module_id, title=title, category=category, level=level,
                content=content, tags_json=[skill_tag], created_by=request.user)
            Quiz.objects.create(quiz_id='Q' + module.module_id, module=module, title=module.title + ' Assessment',
                questions=[{'q': f'What is the primary focus of {module.title}?',
                            'options': [module.content[:80] or module.title, 'Unrelated content'], 'answer': 0}],
                total_questions=1)
            # Notify every active Manager as soon as HR publishes a new course.
            for manager in User.objects.filter(role='Manager', is_active=True):
                create_user_notification(
                    manager, 'New Course',
                    f'HR published a new course: {module.title}. It is now available to assign to employees.')
    except IntegrityError:
        return error('Module ID already exists.', 409)
    return JsonResponse({**module_data(module), 'status': 'created'}, status=201)


@login_required
@require_POST
def api_feedback_delete(request, feedback_id):
    feedback = Feedback.objects.filter(id=feedback_id).first()
    if not feedback: return error('Feedback not found.', 404)
    if feedback.user_id != request.user.id and request.user.role != 'HR':
        return error('Only the author or HR can remove this feedback.', 403)
    feedback.delete()
    return JsonResponse({'status': 'deleted'})


@login_required
@require_POST
def api_issue_certificate(request):
    if request.user.role != 'HR': return error('Only HR can issue certificates.', 403)
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    try:
        recipient = User.objects.get(username=data['username'])
    except (KeyError, TypeError, User.DoesNotExist): return error('Employee not found.', 404)
    # Issue for the module named in the request, or otherwise for the employee's most recently
    # completed course. The employee must have passed that course's quiz first.
    completed = Enrollment.objects.filter(user=recipient, status='Completed').select_related('module')
    if data.get('module_id'):
        completed = completed.filter(module_id=str(data['module_id']))
    enrollment = completed.order_by('-completed_at').first()
    if enrollment is None:
        return error('The employee must complete a module before a certificate can be issued.', 409)
    module = enrollment.module
    cert_id = f'CERT-{timezone.now():%Y%m%d}-{recipient.id}-{module.module_id}'
    cert, _ = Certificate.objects.get_or_create(certificate_id=cert_id, defaults={
        'user': recipient, 'module': module, 'issued_by': request.user, 'verification_status': 'Approved'})
    return JsonResponse({'id': cert.certificate_id, 'status': cert.verification_status})


@login_required
@require_POST
def api_award_puzzle_xp(request):
    badge, created = Badge.objects.get_or_create(user=request.user, title='DFD Puzzle Solver')
    if created:
        request.user.marks += 75
        request.user.save(update_fields=['marks'])
    return JsonResponse({'status': 'awarded' if created else 'already_awarded', 'marks': request.user.marks})


@login_required
@require_POST
def api_mark_notification(request, notification_id):
    n=Notification.objects.filter(id=notification_id,user=request.user).first()
    if not n: return error('Notification not found.',404)
    n.is_read=True; n.save(update_fields=['is_read'])
    return JsonResponse({'status':'read'})


@login_required
@require_POST
def api_scan_overdue_alerts(request):
    if request.user.role not in ['Manager','HR']: return error('Permission denied.',403)
    today = timezone.localdate()
    qs = _tasks_for(request.user).filter(deadline__lt=today).exclude(status='Completed')
    count = 0
    for task in qs:
        task.status = 'Overdue'; task.save(update_fields=['status'])
        # Match the full ID inside parentheses so that TSK-1-M101 never blocks an alert for TSK-1-M1011.
        marker = f'({task.task_id})'
        if not Notification.objects.filter(user=task.assigned_to, type='Overdue Alert', message__contains=marker).exists():
            create_user_notification(task.assigned_to, 'Overdue Alert',
                f'OVERDUE ALERT: {task.title} ({task.task_id}) passed its deadline ({task.deadline}).')
            count += 1
    return JsonResponse({'status':'scanned','overdue_alerts_sent':count})


@login_required
@require_POST
def api_unlock_masterclass(request, module_id):
    try: module = Module.objects.get(module_id=module_id)
    except Module.DoesNotExist: return error('Module not found.', 404)
    if not module.is_hidden_bonus: return error('This module is not locked.', 400)
    if _masterclass_unlocked(request.user): return JsonResponse({'status': 'already_unlocked'})
    if request.user.marks < MASTERCLASS_XP:
        return error(f'You need {MASTERCLASS_XP} XP to unlock this masterclass. You have {request.user.marks} XP.', 403)
    Badge.objects.get_or_create(user=request.user, title=HIDDEN_MODULE_BADGE)
    return JsonResponse({'status': 'unlocked'})


@login_required
@require_POST
def api_time_log(request):
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    try:
        module = Module.objects.get(module_id=data['module_id'])
        seconds = int(data['seconds'])
    except (KeyError, ValueError, TypeError, Module.DoesNotExist): return error('Module and seconds are required.')
    if not _can_see_module(request.user, module): return error('Module not found.', 404)
    if not 1 <= seconds <= 3600: return error('Seconds must be between 1 and 3600 per request.')
    enrollment, _ = Enrollment.objects.get_or_create(user=request.user, module=module,
                                                     defaults={'status': 'In Progress'})
    enrollment.seconds_spent += seconds
    if enrollment.status == 'Assigned': enrollment.status = 'In Progress'
    enrollment.save(update_fields=['seconds_spent', 'status'])
    return JsonResponse({'status': 'logged', 'secondsSpent': enrollment.seconds_spent})


@require_POST
def api_password_reset_request(request):
    # Public endpoint. The answer is the same whether or not the account exists, so it cannot be used to find usernames.
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    username = _text(data.get('username')).lower()
    user = User.objects.filter(username=username, is_active=True).first() if username else None
    if user:
        for hr in User.objects.filter(role='HR', is_active=True):
            create_user_notification(hr, 'Password Reset',
                f'{user.username} requested a password reset. Open Management > Team and press "Reset Password".')
    return JsonResponse({'status': 'requested',
                         'message': 'If the account exists, HR has been notified and will give you a temporary password.'})


@login_required
@require_POST
def api_hr_reset_password(request, username):
    if request.user.role != 'HR': return error('Only HR can reset passwords.', 403)
    try: target = User.objects.get(username=username)
    except User.DoesNotExist: return error('User not found.', 404)
    if target.id == request.user.id: return error('Use Change Password to change your own password.')
    temporary = secrets.token_urlsafe(9)
    target.set_password(temporary)
    target.save(update_fields=['password'])
    Notification.objects.filter(type='Password Reset', message__startswith=f'{target.username} requested').update(is_read=True)
    create_user_notification(target, 'Account',
        'HR reset your password. Ask HR for your temporary password, then sign in and change it.')
    return JsonResponse({'username': target.username, 'temporaryPassword': temporary})


@login_required
@require_POST
def api_change_password(request):
    data = payload(request)
    if not isinstance(data, dict): return error('Invalid JSON.')
    current = data.get('current_password') if isinstance(data.get('current_password'), str) else ''
    new = data.get('new_password') if isinstance(data.get('new_password'), str) else ''
    if not request.user.check_password(current): return error('Current password is incorrect.', 403)
    try: validate_password(new, user=request.user)
    except ValidationError as exc: return error(' '.join(exc.messages))
    request.user.set_password(new)
    request.user.save(update_fields=['password'])
    update_session_auth_hash(request, request.user)
    return JsonResponse({'status': 'changed'})


@login_required
@require_POST
def api_training_request_decision(request, conversation_id):
    conversation, problem = _conversation_for_participant(request, conversation_id)
    if problem:
        return problem
    if request.user.id != conversation.manager_id:
        return error('Only the manager of this conversation can decide on the request.', 403)
    if conversation.category != 'Training Request':
        return error('This conversation is not a training request.')
    if conversation.request_status != 'Pending':
        return error('This request has already been decided.', 409)
    data = payload(request)
    if not isinstance(data, dict):
        return error('Invalid JSON.')
    decision = data.get('decision')
    note = _text(data.get('note'))[:2000]
    employee = conversation.employee
    if decision == 'approve':
        try:
            module = Module.objects.get(module_id=data.get('module_id'))
            deadline = date.fromisoformat(_text(data.get('deadline')) or str(timezone.localdate() + timedelta(days=14)))
        except (Module.DoesNotExist, ValueError, TypeError):
            return error('Choose a course and a valid deadline.')
        if module.is_archived:
            return error('This course is archived. Choose an active course.')
        if not employee.is_active:
            return error('This employee account is not active.')
        _assign_training(request.user, employee, module, deadline, note)
        conversation.request_status = 'Approved'
        body = note or f'Approved. "{module.title}" is assigned to you, due {deadline}.'
    elif decision == 'decline':
        conversation.request_status = 'Declined'
        body = note or 'Your training request was declined for now. Please talk to me if you want to discuss it.'
    else:
        return error('Decision must be approve or decline.')
    with transaction.atomic():
        conversation.save(update_fields=['request_status', 'updated_at'])
        DirectMessage.objects.create(conversation=conversation, sender=request.user, body=body[:4000])
        create_user_notification(employee, 'Training Request',
            f'Your training request "{conversation.subject}" was {conversation.request_status.lower()}.')
    return JsonResponse({'status': conversation.request_status})


@login_required
@require_POST
def api_hr_create_user(request):
    if request.user.role != 'HR':
        return error('Only HR can create accounts.', 403)
    data = payload(request)
    if not isinstance(data, dict):
        return error('Invalid JSON.')
    role = data.get('role') if data.get('role') in ('Employee', 'Manager') else 'Employee'
    fields, problem = _account_fields(data)
    if problem:
        return error(problem, 409 if 'already exists' in problem else 400)
    manager, problem = _resolve_manager(data.get('manager_username')) if role == 'Employee' else (None, None)
    if problem:
        return error(problem)
    user = User.objects.create_user(username=fields['username'], email=fields['email'], password=fields['password'],
                                    first_name=fields['first_name'], last_name=fields['last_name'], role=role,
                                    department=_text(data.get('department')) or 'Software Engineering',
                                    manager=manager, is_active=True)
    return JsonResponse({'status': 'created', 'user': user_data(user)}, status=201)


@login_required
@require_POST
def api_user_update(request, username):
    if request.user.role != 'HR':
        return error('Only HR can update accounts.', 403)
    try: target = User.objects.get(username=username)
    except User.DoesNotExist: return error('User not found.', 404)
    data = payload(request)
    if not isinstance(data, dict):
        return error('Invalid JSON.')
    approved = False
    if 'active' in data:
        active = bool(data.get('active'))
        if target.id == request.user.id and not active:
            return error('You cannot deactivate your own account.')
        approved = active and not target.is_active
        target.is_active = active
    if 'manager_username' in data:
        if target.role != 'Employee':
            return error('Only employees have a manager.')
        manager, problem = _resolve_manager(data.get('manager_username'))
        if problem:
            return error(problem)
        target.manager = manager
    target.save()
    if approved:
        create_user_notification(target, 'Account', 'Your account has been approved. You can now sign in.')
    return JsonResponse({'status': 'updated', 'user': user_data(target)})


@login_required
@require_POST
def api_reject_registration(request, username):
    if request.user.role != 'HR':
        return error('Only HR can reject registrations.', 403)
    target = User.objects.filter(username=username, role='Employee', is_active=False).first()
    if not target:
        return error('Pending registration not found.', 404)
    target.delete()
    return JsonResponse({'status': 'rejected'})


@login_required
@require_POST
def api_archive_module(request, module_id):
    if request.user.role != 'HR':
        return error('Only HR can archive courses.', 403)
    try: module = Module.objects.get(module_id=module_id)
    except Module.DoesNotExist: return error('Module not found.', 404)
    data = payload(request)
    archived = bool(data.get('archived', True)) if isinstance(data, dict) else True
    module.is_archived = archived
    module.save(update_fields=['is_archived'])
    return JsonResponse({'status': 'archived' if archived else 'restored', 'moduleId': module.module_id})


@login_required
@require_POST
def api_delete_module(request, module_id):
    if request.user.role != 'HR':
        return error('Only HR can delete courses.', 403)
    try: module = Module.objects.get(module_id=module_id)
    except Module.DoesNotExist: return error('Module not found.', 404)
    in_use = (Enrollment.objects.filter(module=module).exists() or Task.objects.filter(module=module).exists()
              or Certificate.objects.filter(module=module).exists() or Feedback.objects.filter(module=module).exists())
    if in_use:
        return error('This course already has learners, tasks, certificates, or feedback. Archive it instead.', 409)
    module.delete()
    return JsonResponse({'status': 'deleted', 'moduleId': module_id})


@login_required
@require_http_methods(['GET', 'POST'])
def api_module_quiz(request, module_id):
    if request.user.role != 'HR':
        return error('Only HR can edit quizzes.', 403)
    try: module = Module.objects.get(module_id=module_id)
    except Module.DoesNotExist: return error('Module not found.', 404)
    if request.method == 'GET':
        quiz = getattr(module, 'quiz', None)
        questions = quiz.questions if quiz and isinstance(quiz.questions, list) else []
        return JsonResponse({'moduleId': module.module_id, 'title': module.title,
            'questions': [{'q': q.get('q', ''), 'options': q.get('options', []), 'answer': q.get('answer', 0)}
                          for q in questions if isinstance(q, dict)]})
    data = payload(request)
    if not isinstance(data, dict):
        return error('Invalid JSON.')
    cleaned, problem = _clean_quiz(data.get('questions'))
    if problem:
        return error(problem)
    quiz, _ = Quiz.objects.get_or_create(module=module, defaults={
        'quiz_id': 'Q' + module.module_id, 'title': (module.title + ' Assessment')[:200]})
    quiz.questions = cleaned
    quiz.total_questions = len(cleaned)
    quiz.save(update_fields=['questions', 'total_questions'])
    return JsonResponse({'status': 'saved', 'questions': len(cleaned)})


@require_GET
def verify_certificate(request, cert_id):
    cert = Certificate.objects.select_related('user', 'module').filter(certificate_id=cert_id).first()
    context = {'found': cert is not None, 'valid': bool(cert and cert.verification_status == 'Approved'), 'cert_id': cert_id}
    if cert:
        context.update({'recipient': cert.user.get_full_name() or cert.user.username,
                        'module_title': cert.module.title, 'status': cert.verification_status,
                        'issued': cert.issued_at.date()})
    return render(request, 'verify_certificate.html', context)


def _avatar_url(user):
    if not user.avatar_updated_at:
        return ''
    return f'/avatar/{user.username}/?v={int(user.avatar_updated_at.timestamp())}'


def _can_view_profile(viewer, target):
    return (viewer.id == target.id or viewer.role == 'HR'
            or (viewer.role == 'Manager' and target.manager_id == viewer.id))


def _can_edit_profile(viewer, target):
    return viewer.id == target.id or viewer.role == 'HR'


def _profile_payload(target, viewer):
    data = user_data(target)
    data['milestoneStage'] = target.milestone_stage
    data['certificates'] = [{'id': c.certificate_id, 'moduleTitle': c.module.title,
                             'status': c.verification_status, 'date': c.issued_at.date().isoformat()}
                            for c in Certificate.objects.filter(user=target).select_related('module').order_by('-issued_at')]
    data['canEdit'] = _can_edit_profile(viewer, target)
    return data


@login_required
@require_http_methods(['GET', 'POST'])
def api_profile(request, username):
    try: target = User.objects.get(username=username)
    except User.DoesNotExist: return error('User not found.', 404)
    if not _can_view_profile(request.user, target):
        return error('You can view your own profile, your team members, or any profile as HR.', 403)
    if request.method == 'POST':
        if not _can_edit_profile(request.user, target):
            return error('You cannot edit this profile.', 403)
        data = payload(request)
        if not isinstance(data, dict):
            return error('Invalid JSON.')
        name, email, department = _text(data.get('name')), _text(data.get('email')), _text(data.get('department'))
        if not name or len(name) > 120:
            return error('Full name is required (120 characters or less).')
        try:
            validate_email(email)
        except ValidationError:
            return error('Please enter a valid email address.')
        if len(department) > 100:
            return error('Department must be 100 characters or less.')
        if User.objects.filter(email__iexact=email).exclude(pk=target.pk).exists():
            return error('That email is already used by another account.', 409)
        first, *last = name.split()
        target.first_name, target.last_name, target.email = first, ' '.join(last), email
        if department:
            target.department = department
        update_fields = ['first_name', 'last_name', 'email', 'department']
        if 'employee_id' in data:
            if request.user.role != 'HR':
                return error('Only HR can change the employee ID.', 403)
            employee_id = _text(data.get('employee_id'))
            if not EMPLOYEE_ID_RE.match(employee_id):
                return error('Employee ID can use letters, numbers, - and _ (20 characters at most).')
            target.employee_id = employee_id
            update_fields.append('employee_id')
        target.save(update_fields=update_fields)
    return JsonResponse({'profile': _profile_payload(target, request.user)})


@login_required
@require_POST
def api_profile_avatar(request, username):
    try: target = User.objects.get(username=username)
    except User.DoesNotExist: return error('User not found.', 404)
    if not _can_edit_profile(request.user, target):
        return error('You cannot change this photo.', 403)
    upload = request.FILES.get('avatar')
    if upload is None:
        return error('Choose a photo to upload.')
    if upload.size > AVATAR_MAX_BYTES:
        return error('The photo must be 2 MB or smaller.')
    try:
        processed = process_avatar(upload.read())
    except AvatarError as exc:
        return error(str(exc))
    with transaction.atomic():
        ProfilePhoto.objects.update_or_create(user=target, defaults={'data': processed, 'content_type': 'image/jpeg'})
        target.avatar_updated_at = timezone.now()
        target.save(update_fields=['avatar_updated_at'])
    return JsonResponse({'avatarUrl': _avatar_url(target)})


@login_required
@require_POST
def api_profile_avatar_remove(request, username):
    try: target = User.objects.get(username=username)
    except User.DoesNotExist: return error('User not found.', 404)
    if not _can_edit_profile(request.user, target):
        return error('You cannot change this photo.', 403)
    ProfilePhoto.objects.filter(user=target).delete()
    target.avatar_updated_at = None
    target.save(update_fields=['avatar_updated_at'])
    return JsonResponse({'avatarUrl': ''})


@login_required
@require_GET
def api_avatar(request, username):
    target = User.objects.filter(username=username).first()
    # Same 404 for "no photo" and "not allowed", so the endpoint does not reveal who has an account.
    if target is None or not _can_view_profile(request.user, target):
        raise Http404('No profile photo.')
    photo = ProfilePhoto.objects.filter(user=target).first()
    if photo is None:
        raise Http404('No profile photo.')
    response = HttpResponse(bytes(photo.data), content_type=photo.content_type)
    response['Cache-Control'] = 'private, max-age=86400'
    return response