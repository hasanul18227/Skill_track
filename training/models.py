from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    ROLE_CHOICES = [
        ("Employee", "Employee"),
        ("Manager", "Manager"),
        ("HR", "HR"),
    ]
    STAGE_CHOICES = [
        ("Beginner", "Beginner"),
        ("Intermediate", "Intermediate"),
        ("Advanced", "Advanced"),
    ]
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="Employee")
    department = models.CharField(max_length=100, default="Software Engineering")
    progress_percent = models.PositiveIntegerField(default=0)
    marks = models.PositiveIntegerField(default=0)
    milestone_stage = models.CharField(max_length=20, choices=STAGE_CHOICES, default="Beginner")
    employee_id = models.CharField(max_length=20, blank=True, default="")
    # Each employee belongs to one manager's team. HR assigns it.
    manager = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="team_members", limit_choices_to={"role": "Manager"})
    avatar_updated_at = models.DateTimeField(null=True, blank=True)  # set while a profile photo exists

    def update_milestone(self, commit=True):
        if self.progress_percent >= 75:
            self.milestone_stage = "Advanced"
        elif self.progress_percent >= 40:
            self.milestone_stage = "Intermediate"
        else:
            self.milestone_stage = "Beginner"
        if commit:
            self.save(update_fields=["milestone_stage"])


class Module(models.Model):
    LEVEL_CHOICES = [
        ("Beginner", "Beginner"),
        ("Intermediate", "Intermediate"),
        ("Advanced", "Advanced"),
    ]
    module_id = models.CharField(max_length=20, primary_key=True)
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default="Beginner")
    content = models.TextField()
    tags_json = models.JSONField(default=list)
    deadline = models.DateField(null=True, blank=True)
    is_hidden_bonus = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)  # archived courses are hidden from new assignments
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="created_modules"
    )

    def __str__(self):
        return f"[{self.module_id}] {self.title}"


class Enrollment(models.Model):
    STATUS_CHOICES = [
        ("Assigned", "Assigned"),
        ("In Progress", "In Progress"),
        ("Completed", "Completed"),
        ("Overdue", "Overdue"),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="enrollments")
    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name="enrollments")
    assigned_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="assigned_enrollments"
    )
    progress = models.PositiveIntegerField(default=0)
    quiz_score = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Assigned")
    seconds_spent = models.PositiveIntegerField(default=0)  # time spent reading lessons
    deadline = models.DateField(null=True, blank=True)
    enrolled_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("user", "module")


class SkillScore(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="skill_scores")
    skill_name = models.CharField(max_length=80)
    current_score = models.PositiveIntegerField(default=50)
    target_score = models.PositiveIntegerField(default=85)

    class Meta:
        unique_together = ("user", "skill_name")


class Quiz(models.Model):
    quiz_id = models.CharField(max_length=20, primary_key=True)
    module = models.OneToOneField(Module, on_delete=models.CASCADE, related_name="quiz")
    title = models.CharField(max_length=200)
    questions = models.JSONField(default=list)
    total_questions = models.PositiveIntegerField(default=5)
    deadline = models.DateField(null=True, blank=True)


class Task(models.Model):
    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("In Progress", "In Progress"),
        ("Completed", "Completed"),
        ("Overdue", "Overdue"),
    ]
    task_id = models.CharField(max_length=20, primary_key=True)
    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name="tasks", null=True, blank=True)
    assigned_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="assigned_tasks"
    )
    assigned_to = models.ForeignKey(User, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Pending")
    deadline = models.DateField()


class Badge(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="badges")
    title = models.CharField(max_length=100)
    awarded_at = models.DateTimeField(auto_now_add=True)


class Certificate(models.Model):
    STATUS_CHOICES = [
        ("Pending HR Review", "Pending HR Review"),
        ("Approved", "Approved"),
        ("Rejected", "Rejected"),
    ]
    certificate_id = models.CharField(max_length=30, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="certificates")
    module = models.ForeignKey(Module, on_delete=models.CASCADE)
    issued_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="issued_certificates"
    )
    verification_status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="Pending HR Review")
    issued_at = models.DateTimeField(auto_now_add=True)


class Feedback(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="feedbacks")
    module = models.ForeignKey(Module, on_delete=models.CASCADE, related_name="feedbacks")
    rating = models.PositiveSmallIntegerField(default=5)
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    type = models.CharField(max_length=40, default="System")
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Conversation(models.Model):
    CATEGORY_CHOICES = [
        ("Training Request", "Training Request"),
        ("Training Issue", "Training Issue"),
        ("General Question", "General Question"),
    ]
    employee = models.ForeignKey(User, on_delete=models.CASCADE, related_name="employee_conversations")
    manager = models.ForeignKey(User, on_delete=models.CASCADE, related_name="manager_conversations")
    subject = models.CharField(max_length=140)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES, default="General Question")
    # For Training Request conversations: "" (none), "Pending", "Approved" or "Declined".
    request_status = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return f"{self.subject} ({self.employee.username} → {self.manager.username})"


class DirectMessage(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sent_direct_messages")
    body = models.TextField(max_length=4000)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Message from {self.sender.username} in conversation {self.conversation_id}"


class ProfilePhoto(models.Model):
    """Profile photo bytes, stored in the database so they survive redeploys on hosts with ephemeral disks."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="photo")
    data = models.BinaryField()
    content_type = models.CharField(max_length=30, default="image/jpeg")
    updated_at = models.DateTimeField(auto_now=True)
