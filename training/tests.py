import json
from datetime import date

from django.test import TestCase
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.core.management import call_command

from .models import Certificate, Conversation, DirectMessage, Enrollment, Module, Notification, ProfilePhoto, Quiz, Task

User = get_user_model()
PASSWORD = "StrongPass123!"


class DemoAccountSeedCommandTests(TestCase):
    def test_reset_passwords_flag_applies_default_password_to_all_demo_accounts(self):
        sohan = User.objects.create_user(username="sohan", password="PreviousPass123!", role="Employee")

        call_command("seed_demo", verbosity=0)
        sohan.refresh_from_db()
        self.assertTrue(sohan.check_password("PreviousPass123!"))

        call_command("seed_demo", reset_passwords=True, verbosity=0)
        for username in ("sohan", "tanvir", "shumaiya"):
            with self.subTest(username=username):
                self.assertTrue(User.objects.get(username=username).check_password("1234Demo!"))


class EmployeeManagerMessagingTests(TestCase):
    def setUp(self):
        self.employee = User.objects.create_user(username="employee1", password=PASSWORD, role="Employee")
        self.manager = User.objects.create_user(username="manager1", password=PASSWORD, role="Manager")
        self.other_employee = User.objects.create_user(username="employee2", password=PASSWORD, role="Employee")

    def post_json(self, url, data):
        return self.client.post(url, data=json.dumps(data), content_type="application/json")

    def test_employee_can_start_training_request_and_manager_sees_it(self):
        self.client.force_login(self.employee)
        response = self.post_json("/api/messages/conversations/create/", {
            "manager_username": self.manager.username,
            "category": "Training Request",
            "subject": "Python training request",
            "message": "Please arrange advanced Python training.",
        })
        self.assertEqual(response.status_code, 201)
        conversation = Conversation.objects.get()
        self.assertEqual(conversation.employee, self.employee)
        self.assertEqual(conversation.manager, self.manager)
        self.assertEqual(DirectMessage.objects.filter(conversation=conversation).count(), 1)

        self.client.force_login(self.manager)
        inbox = self.client.get("/api/messages/conversations/")
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(len(inbox.json()["conversations"]), 1)
        self.assertEqual(inbox.json()["conversations"][0]["unreadCount"], 1)

    def test_manager_can_reply_and_employee_can_read_reply(self):
        conversation = Conversation.objects.create(
            employee=self.employee, manager=self.manager, subject="Help needed", category="Training Issue"
        )
        DirectMessage.objects.create(conversation=conversation, sender=self.employee, body="I cannot open the quiz.")
        self.client.force_login(self.manager)
        response = self.post_json(f"/api/messages/conversations/{conversation.id}/reply/", {"message": "I will check the quiz access."})
        self.assertEqual(response.status_code, 200)

        self.client.force_login(self.employee)
        detail = self.client.get(f"/api/messages/conversations/{conversation.id}/")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.json()["messages"]), 2)
        self.assertTrue(detail.json()["messages"][1]["isMine"] is False)

    def test_non_participant_cannot_read_or_reply(self):
        conversation = Conversation.objects.create(
            employee=self.employee, manager=self.manager, subject="Private issue", category="General Question"
        )
        self.client.force_login(self.other_employee)
        detail = self.client.get(f"/api/messages/conversations/{conversation.id}/")
        reply = self.post_json(f"/api/messages/conversations/{conversation.id}/reply/", {"message": "Trying to intrude"})
        self.assertEqual(detail.status_code, 403)
        self.assertEqual(reply.status_code, 403)


class RealTimeCourseNotificationTests(TestCase):
    def setUp(self):
        self.hr = User.objects.create_user(username="hr_admin", password=PASSWORD, role="HR")
        self.manager_one = User.objects.create_user(username="manager_one", password=PASSWORD, role="Manager")
        self.manager_two = User.objects.create_user(username="manager_two", password=PASSWORD, role="Manager")
        self.employee = User.objects.create_user(username="employee_one", password=PASSWORD, role="Employee",
                                                 manager=self.manager_one)

    def post_json(self, url, data):
        return self.client.post(url, data=json.dumps(data), content_type="application/json")

    def test_hr_course_creation_notifies_every_active_manager(self):
        self.client.force_login(self.hr)
        response = self.post_json("/api/modules/create/", {
            "id": "RT-1",
            "title": "Python Advanced Training",
            "category": "Programming",
            "level": "Advanced",
            "content": "Advanced Python concepts and practical exercises.",
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            Notification.objects.filter(type="New Course", message__contains="Python Advanced Training").count(),
            2,
        )
        self.assertTrue(Notification.objects.filter(user=self.manager_one, type="New Course").exists())
        self.assertTrue(Notification.objects.filter(user=self.manager_two, type="New Course").exists())

    def test_manager_course_assignment_notifies_selected_employee(self):
        Module.objects.create(
            module_id="RT-2", title="Django API Training", category="Backend",
            level="Intermediate", content="Build Django APIs.", created_by=self.hr,
        )
        self.client.force_login(self.manager_one)
        response = self.post_json("/api/assign/", {
            "employee_username": self.employee.username,
            "module_id": "RT-2",
            "deadline": "2026-12-15",
        })
        self.assertEqual(response.status_code, 200)
        notification = Notification.objects.get(user=self.employee, type="Assignment")
        self.assertIn("Django API Training", notification.message)
        self.assertFalse(Notification.objects.filter(user=self.manager_two, type="Assignment").exists())


class SecurityAndProgressRegressionTests(TestCase):
    """Regression tests for the bug-fix round (quiz rewards, task ownership, answer key, validation)."""

    def setUp(self):
        self.hr = User.objects.create_user(username="hr_one", password=PASSWORD, role="HR")
        self.manager = User.objects.create_user(username="manager_x", password=PASSWORD, role="Manager")
        self.employee = User.objects.create_user(username="employee_x", password=PASSWORD, role="Employee",
                                                 manager=self.manager)
        self.other = User.objects.create_user(username="employee_y", password=PASSWORD, role="Employee")
        self.module = Module.objects.create(
            module_id="SEC1", title="Security Basics", category="Backend", level="Beginner",
            content="Security content", tags_json=["Security"],
        )
        Quiz.objects.create(
            quiz_id="QSEC1", module=self.module, title="Security Assessment", total_questions=1,
            questions=[{"q": "Pick the first option", "options": ["Correct", "Wrong"], "answer": 0}],
        )

    def post_json(self, url, data):
        return self.client.post(url, data=json.dumps(data), content_type="application/json")

    def test_quiz_answer_key_is_not_sent_to_browser(self):
        self.client.force_login(self.employee)
        modules = self.client.get("/api/modules/").json()["modules"]
        module = next(m for m in modules if m["id"] == "SEC1")
        self.assertEqual(len(module["quiz"]), 1)
        self.assertNotIn("answer", module["quiz"][0])

    def test_quiz_rewards_are_granted_only_once(self):
        self.client.force_login(self.employee)
        first = self.post_json("/api/quiz/submit/", {"module_id": "SEC1", "answers": [0]})
        second = self.post_json("/api/quiz/submit/", {"module_id": "SEC1", "answers": [0]})
        self.assertTrue(first.json()["passed"])
        self.assertTrue(second.json()["passed"])
        self.employee.refresh_from_db()
        self.assertEqual(self.employee.marks, 150)

    def test_manager_cannot_overwrite_another_employees_task(self):
        victim_task = Task.objects.create(
            task_id="VICTIM1", title="Victim task", assigned_to=self.other,
            assigned_by=self.hr, deadline=date(2030, 1, 1),
        )
        self.client.force_login(self.manager)
        response = self.post_json("/api/assign/", {
            "employee_username": self.employee.username,
            "module_id": "SEC1",
            "deadline": "2030-02-01",
            "task_id": "VICTIM1",
        })
        self.assertEqual(response.status_code, 200)
        victim_task.refresh_from_db()
        self.assertEqual(victim_task.assigned_to, self.other)

    def test_completing_a_task_does_not_allow_a_certificate_without_the_quiz(self):
        Enrollment.objects.create(user=self.employee, module=self.module, status="Assigned")
        Task.objects.create(
            task_id="TSKX", module=self.module, title="Complete Security Basics",
            assigned_to=self.employee, assigned_by=self.manager, deadline=date(2030, 1, 1),
        )
        self.client.force_login(self.employee)
        response = self.client.post("/api/tasks/TSKX/complete/")
        self.assertEqual(response.status_code, 200)
        enrollment = Enrollment.objects.get(user=self.employee, module=self.module)
        self.assertNotEqual(enrollment.status, "Completed")
        certificate = self.post_json("/api/certificates/request/", {"module_id": "SEC1"})
        self.assertEqual(certificate.status_code, 409)

    def test_registration_rejects_unsafe_username(self):
        response = self.post_json("/api/auth/register/", {
            "name": "Bad User",
            "email": "bad@example.com",
            "username": "x'><img src=x>",
            "password": PASSWORD,
            "role": "Employee",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(User.objects.filter(email="bad@example.com").exists())

    def test_module_id_must_be_safe_and_short(self):
        self.client.force_login(self.hr)
        response = self.post_json("/api/modules/create/", {
            "id": "M1'\")",
            "title": "Unsafe id course",
            "content": "Content",
        })
        self.assertEqual(response.status_code, 400)


class V3FeatureTests(TestCase):
    """Tests for the feature fixes: real stats, locked masterclass, password flows, course editing, time tracking."""

    def setUp(self):
        self.hr = User.objects.create_user(username="hr_v3", password=PASSWORD, role="HR")
        self.employee = User.objects.create_user(username="emp_v3", password=PASSWORD, role="Employee")
        self.colleague = User.objects.create_user(username="emp_v3b", password=PASSWORD, role="Employee", marks=900)
        Module.objects.create(module_id="M999", title="Masterclass", category="AI", level="Advanced",
                              content="Hidden content", is_hidden_bonus=True, created_by=self.hr)
        Module.objects.create(module_id="PUB1", title="Public course", category="Backend", level="Beginner",
                              content="Open content", created_by=self.hr)

    def post_json(self, url, data):
        return self.client.post(url, data=json.dumps(data), content_type="application/json")

    def test_hidden_masterclass_is_hidden_until_unlocked_with_xp(self):
        self.client.force_login(self.employee)
        ids = [m["id"] for m in self.client.get("/api/modules/").json()["modules"]]
        self.assertNotIn("M999", ids)
        self.assertIn("PUB1", ids)
        self.assertEqual(self.client.post("/api/modules/M999/unlock/").status_code, 403)
        self.employee.marks = 400
        self.employee.save(update_fields=["marks"])
        self.assertEqual(self.client.post("/api/modules/M999/unlock/").status_code, 200)
        ids = [m["id"] for m in self.client.get("/api/modules/").json()["modules"]]
        self.assertIn("M999", ids)

    def test_hr_reset_gives_a_working_temporary_password(self):
        self.client.force_login(self.hr)
        response = self.client.post(f"/api/users/{self.employee.username}/reset-password/")
        self.assertEqual(response.status_code, 200)
        temporary = response.json()["temporaryPassword"]
        self.client.logout()
        self.assertFalse(self.client.login(username=self.employee.username, password=PASSWORD))
        self.assertTrue(self.client.login(username=self.employee.username, password=temporary))

    def test_password_reset_request_notifies_hr_and_does_not_reveal_accounts(self):
        known = self.post_json("/api/auth/password-reset-request/", {"username": self.employee.username})
        unknown = self.post_json("/api/auth/password-reset-request/", {"username": "nobody_here"})
        self.assertEqual(known.status_code, 200)
        self.assertEqual(unknown.status_code, 200)
        self.assertEqual(known.json()["status"], unknown.json()["status"])
        self.assertTrue(Notification.objects.filter(user=self.hr, type="Password Reset").exists())

    def test_hr_saving_an_existing_course_id_updates_it(self):
        self.client.force_login(self.hr)
        first = self.post_json("/api/modules/create/", {"id": "PUB2", "title": "Old title", "content": "Body"})
        self.assertEqual(first.status_code, 201)
        second = self.post_json("/api/modules/create/", {"id": "PUB2", "title": "New title", "content": "Body"})
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json()["status"], "updated")
        self.assertEqual(Module.objects.get(module_id="PUB2").title, "New title")

    def test_time_log_accumulates_hours_for_the_dashboard(self):
        self.client.force_login(self.employee)
        for seconds in (1800, 1800):
            response = self.post_json("/api/time/log/", {"module_id": "PUB1", "seconds": seconds})
            self.assertEqual(response.status_code, 200)
        enrollment = Enrollment.objects.get(user=self.employee, module_id="PUB1")
        self.assertEqual(enrollment.seconds_spent, 3600)
        self.assertEqual(self.client.get("/api/bootstrap/").json()["user"]["hoursLearned"], 1.0)

    def test_leaderboard_lists_every_employee_not_only_the_signed_in_user(self):
        self.client.force_login(self.employee)
        board = self.client.get("/api/bootstrap/").json()["leaderboard"]
        usernames = [row["username"] for row in board]
        self.assertIn(self.colleague.username, usernames)
        self.assertEqual(board[0]["username"], self.colleague.username)

    def test_change_password_needs_the_current_password(self):
        self.client.force_login(self.employee)
        wrong = self.post_json("/api/auth/change-password/", {"current_password": "wrong-one", "new_password": "BrandNew2024!"})
        self.assertEqual(wrong.status_code, 403)
        right = self.post_json("/api/auth/change-password/", {"current_password": PASSWORD, "new_password": "BrandNew2024!"})
        self.assertEqual(right.status_code, 200)
        self.employee.refresh_from_db()
        self.assertTrue(self.employee.check_password("BrandNew2024!"))


class V4TeamApprovalTests(TestCase):
    """Team scope, account approval, sign-in throttle, training request decisions, course/quiz admin, verify page."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.hr = User.objects.create_user(username="hr_v4", password=PASSWORD, role="HR")
        self.manager = User.objects.create_user(username="mgr_v4", password=PASSWORD, role="Manager")
        self.other_manager = User.objects.create_user(username="mgr_v4b", password=PASSWORD, role="Manager")
        self.team_emp = User.objects.create_user(username="team_v4", password=PASSWORD, role="Employee", manager=self.manager)
        self.outside_emp = User.objects.create_user(username="out_v4", password=PASSWORD, role="Employee", manager=self.other_manager)
        self.course = Module.objects.create(module_id="V4C1", title="Team course", category="Backend",
                                            level="Beginner", content="Body", created_by=self.hr)

    def post_json(self, url, data):
        return self.client.post(url, data=json.dumps(data), content_type="application/json")

    def test_new_registration_waits_for_hr_approval(self):
        response = self.post_json("/api/auth/register/", {"name": "New Person", "email": "new@example.com",
                                                          "username": "new_person", "password": PASSWORD, "role": "Employee"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["status"], "pending")
        blocked = self.post_json("/api/auth/login/", {"username": "new_person", "password": PASSWORD})
        self.assertEqual(blocked.status_code, 403)
        self.client.force_login(self.hr)
        approved = self.post_json("/api/users/new_person/update/", {"active": True})
        self.assertEqual(approved.status_code, 200)
        self.client.logout()
        self.assertEqual(self.post_json("/api/auth/login/", {"username": "new_person", "password": PASSWORD}).status_code, 200)

    def test_manager_sees_only_their_team(self):
        self.client.force_login(self.manager)
        usernames = [u["username"] for u in self.client.get("/api/bootstrap/").json()["users"]]
        self.assertIn(self.team_emp.username, usernames)
        self.assertNotIn(self.outside_emp.username, usernames)

    def test_manager_cannot_assign_to_someone_outside_the_team(self):
        self.client.force_login(self.manager)
        outside = self.post_json("/api/assign/", {"employee_username": self.outside_emp.username, "module_id": "V4C1", "deadline": "2030-01-01"})
        inside = self.post_json("/api/assign/", {"employee_username": self.team_emp.username, "module_id": "V4C1", "deadline": "2030-01-01"})
        self.assertEqual(outside.status_code, 403)
        self.assertEqual(inside.status_code, 200)

    def test_sign_in_is_throttled_after_repeated_wrong_passwords(self):
        for _ in range(5):
            self.assertEqual(self.post_json("/api/auth/login/", {"username": "team_v4", "password": "wrong-pass"}).status_code, 401)
        self.assertEqual(self.post_json("/api/auth/login/", {"username": "team_v4", "password": "wrong-pass"}).status_code, 429)
        self.assertEqual(self.post_json("/api/auth/login/", {"username": "team_v4", "password": PASSWORD}).status_code, 429)

    def test_training_request_can_be_approved_and_decided_only_once(self):
        conversation = Conversation.objects.create(employee=self.team_emp, manager=self.manager, subject="Need Django",
                                                   category="Training Request", request_status="Pending")
        self.client.force_login(self.manager)
        approved = self.post_json(f"/api/messages/conversations/{conversation.id}/decision/",
                                  {"decision": "approve", "module_id": "V4C1", "deadline": "2030-03-01"})
        self.assertEqual(approved.status_code, 200)
        conversation.refresh_from_db()
        self.assertEqual(conversation.request_status, "Approved")
        self.assertTrue(Task.objects.filter(assigned_to=self.team_emp, module_id="V4C1").exists())
        again = self.post_json(f"/api/messages/conversations/{conversation.id}/decision/", {"decision": "decline"})
        self.assertEqual(again.status_code, 409)

    def test_training_request_can_be_declined(self):
        conversation = Conversation.objects.create(employee=self.team_emp, manager=self.manager, subject="Maybe later",
                                                   category="Training Request", request_status="Pending")
        self.client.force_login(self.manager)
        response = self.post_json(f"/api/messages/conversations/{conversation.id}/decision/", {"decision": "decline", "note": "Next quarter."})
        self.assertEqual(response.status_code, 200)
        conversation.refresh_from_db()
        self.assertEqual(conversation.request_status, "Declined")

    def test_quiz_builder_validates_answers_and_saves(self):
        self.client.force_login(self.hr)
        bad = self.post_json("/api/modules/V4C1/quiz/", {"questions": [{"q": "Which one?", "options": ["A", "B"], "answer": 5}]})
        self.assertEqual(bad.status_code, 400)
        good = self.post_json("/api/modules/V4C1/quiz/", {"questions": [{"q": "Which one is right?", "options": ["A", "B", "C"], "answer": 2}]})
        self.assertEqual(good.status_code, 200)
        saved = self.client.get("/api/modules/V4C1/quiz/").json()["questions"]
        self.assertEqual(saved[0]["answer"], 2)

    def test_archived_course_is_hidden_from_employees_and_cannot_be_deleted_when_used(self):
        self.client.force_login(self.hr)
        self.assertEqual(self.post_json("/api/modules/V4C1/archive/", {"archived": True}).status_code, 200)
        self.client.logout()
        self.client.force_login(self.team_emp)
        ids = [m["id"] for m in self.client.get("/api/modules/").json()["modules"]]
        self.assertNotIn("V4C1", ids)
        self.client.logout()
        self.client.force_login(self.hr)
        Enrollment.objects.create(user=self.team_emp, module=self.course, status="Assigned")
        self.assertEqual(self.post_json("/api/modules/V4C1/delete/", {}).status_code, 409)

    def test_hr_creates_an_active_employee_under_a_manager(self):
        self.client.force_login(self.hr)
        response = self.post_json("/api/users/create/", {"name": "Created Person", "email": "created@example.com",
                                                         "username": "created_v4", "password": PASSWORD,
                                                         "role": "Employee", "manager_username": self.manager.username})
        self.assertEqual(response.status_code, 201)
        created = User.objects.get(username="created_v4")
        self.assertTrue(created.is_active)
        self.assertEqual(created.manager, self.manager)

    def test_verify_page_shows_valid_pending_and_unknown_certificates(self):
        approved = Certificate.objects.create(certificate_id="CERT-V4-OK", user=self.team_emp, module=self.course,
                                              verification_status="Approved")
        Certificate.objects.create(certificate_id="CERT-V4-WAIT", user=self.team_emp, module=self.course)
        self.assertContains(self.client.get(f"/verify/{approved.certificate_id}/"), "Certificate is valid")
        self.assertContains(self.client.get("/verify/CERT-V4-WAIT/"), "not yet approved")
        self.assertContains(self.client.get("/verify/CERT-NOPE/"), "No certificate matches")


class V5ProfileTests(TestCase):
    """Profile page rules (who can view and edit), employee ID, and profile photos (stored in the database)."""

    def setUp(self):
        self.hr = User.objects.create_user(username="hr_v5", password=PASSWORD, role="HR")
        self.manager = User.objects.create_user(username="mgr_v5", password=PASSWORD, role="Manager")
        self.team_emp = User.objects.create_user(username="team_v5", password=PASSWORD, role="Employee",
                                                 manager=self.manager, first_name="Team", last_name="Member")
        self.outsider = User.objects.create_user(username="out_v5", password=PASSWORD, role="Employee")

    def png_upload(self):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image
        buffer = io.BytesIO()
        Image.new("RGB", (40, 60), "teal").save(buffer, format="PNG")
        return SimpleUploadedFile("avatar.png", buffer.getvalue(), content_type="image/png")

    def post_json(self, url, data):
        return self.client.post(url, data=json.dumps(data), content_type="application/json")

    def test_employee_views_own_profile_but_not_a_colleague(self):
        self.client.force_login(self.team_emp)
        self.assertEqual(self.client.get(f"/api/profile/{self.team_emp.username}/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/profile/{self.outsider.username}/").status_code, 403)

    def test_manager_views_team_member_but_not_outsider(self):
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(f"/api/profile/{self.team_emp.username}/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/profile/{self.outsider.username}/").status_code, 403)

    def test_employee_edits_own_details(self):
        self.client.force_login(self.team_emp)
        response = self.post_json(f"/api/profile/{self.team_emp.username}/",
                                  {"name": "Team Member", "email": "team.new@example.com", "department": "QA"})
        self.assertEqual(response.status_code, 200)
        self.team_emp.refresh_from_db()
        self.assertEqual(self.team_emp.department, "QA")
        self.assertEqual(self.team_emp.email, "team.new@example.com")

    def test_employee_cannot_change_their_own_employee_id(self):
        self.client.force_login(self.team_emp)
        response = self.post_json(f"/api/profile/{self.team_emp.username}/",
                                  {"name": "Team Member", "email": "team.new@example.com", "department": "QA",
                                   "employee_id": "E-100"})
        self.assertEqual(response.status_code, 403)

    def test_manager_cannot_edit_a_team_member(self):
        self.client.force_login(self.manager)
        response = self.post_json(f"/api/profile/{self.team_emp.username}/",
                                  {"name": "Hacked", "email": "hacked@example.com", "department": "X"})
        self.assertEqual(response.status_code, 403)

    def test_duplicate_email_is_rejected(self):
        self.client.force_login(self.team_emp)
        response = self.post_json(f"/api/profile/{self.team_emp.username}/",
                                  {"name": "Team Member", "email": self.outsider.email, "department": "QA"})
        self.assertEqual(response.status_code, 409)

    def test_hr_can_edit_any_profile_and_set_employee_id(self):
        self.client.force_login(self.hr)
        response = self.post_json(f"/api/profile/{self.team_emp.username}/",
                                  {"name": "Team Member", "email": "team@example.com", "department": "Data",
                                   "employee_id": "EMP-042"})
        self.assertEqual(response.status_code, 200)
        self.team_emp.refresh_from_db()
        self.assertEqual(self.team_emp.employee_id, "EMP-042")

    def test_avatar_upload_is_stored_and_served_as_jpeg(self):
        self.client.force_login(self.team_emp)
        response = self.client.post(f"/api/profile/{self.team_emp.username}/avatar/", {"avatar": self.png_upload()})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["avatarUrl"])
        served = self.client.get(f"/avatar/{self.team_emp.username}/")
        self.assertEqual(served.status_code, 200)
        self.assertEqual(served["Content-Type"], "image/jpeg")

    def test_non_image_avatar_is_rejected(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_login(self.team_emp)
        fake = SimpleUploadedFile("notes.txt", b"this is not an image", content_type="text/plain")
        response = self.client.post(f"/api/profile/{self.team_emp.username}/avatar/", {"avatar": fake})
        self.assertEqual(response.status_code, 400)

    def test_avatar_can_be_removed(self):
        self.client.force_login(self.team_emp)
        self.client.post(f"/api/profile/{self.team_emp.username}/avatar/", {"avatar": self.png_upload()})
        self.assertEqual(self.client.post(f"/api/profile/{self.team_emp.username}/avatar/remove/").status_code, 200)
        self.assertEqual(self.client.get(f"/avatar/{self.team_emp.username}/").status_code, 404)

    def test_manager_cannot_change_a_team_members_avatar(self):
        self.client.force_login(self.manager)
        response = self.client.post(f"/api/profile/{self.team_emp.username}/avatar/", {"avatar": self.png_upload()})
        self.assertEqual(response.status_code, 403)


class SecurityRoundFiveTests(TestCase):
    """Photo access follows profile access, and the sign-in throttle ignores client-supplied addresses."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.manager = User.objects.create_user(username="mgr_sec", password=PASSWORD, role="Manager")
        self.team_emp = User.objects.create_user(username="team_sec", password=PASSWORD, role="Employee", manager=self.manager)
        self.outsider = User.objects.create_user(username="out_sec", password=PASSWORD, role="Employee")
        ProfilePhoto.objects.create(user=self.team_emp, data=b"\xff\xd8\xff\xe0fake-jpeg", content_type="image/jpeg")
        self.team_emp.avatar_updated_at = timezone.now()
        self.team_emp.save(update_fields=["avatar_updated_at"])

    def test_colleague_outside_the_team_cannot_fetch_the_photo(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(f"/avatar/{self.team_emp.username}/").status_code, 404)

    def test_team_manager_can_fetch_the_photo(self):
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(f"/avatar/{self.team_emp.username}/").status_code, 200)

    def test_throttle_uses_the_address_added_by_the_proxy(self):
        from django.test import RequestFactory
        from .views import _client_ip
        request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9")
        self.assertEqual(_client_ip(request), "203.0.113.9")
