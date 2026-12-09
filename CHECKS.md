# Integration repair notes

## Preserved
- Original HTML styling, module cards, charts, puzzle visuals, and architecture content.
- The original Employee dashboard is retained; separate role-specific Manager and HR dashboards have been added.
- Existing Django models and the original AI recommendation engine.
- Existing project folder structure and Java OOP / SQL reference files.

## Fixed / connected
- Login, registration, logout, and authenticated session restore now use Django sessions.
- Sign Out now sends CSRF-protected POST requests, verifies the server session is cleared, hides the complete authenticated sidebar/header/workspace, and returns to the login screen. If the server rejects logout, the authenticated view stays open and an error is shown.
- CSRF protection is retained for write requests.
- The UI loads user, module, task, certificate, feedback, and notification data from Django.
- Module assignment is Manager/HR-only; training repository creation is HR-only, enforced server-side.
- Employee, Manager, and HR dashboards and navigation are separated by the authenticated account role.
- Manager dashboard shows employee progress and open/overdue work; HR dashboard shows certificate review, repository totals, and feedback.
- Quiz answers are graded by Django; passing results update enrollment, score, progress, skill scores, and badge records.
- Task completion updates persistent task/enrollment/user progress records.
- Feedback submission/removal is database-backed with ownership/HR authorization.
- Certificate request and HR approval/issue actions are database-backed.
- Notifications are stored and read state is persistent; Django Channels WebSockets now push new notifications instantly to the authenticated recipient.
- Employee-to-Manager conversations and individual messages are stored in the database; only the employee and selected manager can read or reply in that conversation. New messages create a notification for the recipient.
- AI recommendations call the existing Python recommendation engine through the backend.
- Overdue scans are restricted to Manager/HR and avoid repeatedly creating the same alert.
- Self-registration is restricted to Employee; Manager and HR demo accounts are provisioned by the seed command.
- Username-only unauthenticated password changes were removed for security.

## Checks completed in this build environment
- Python syntax compilation: passed (`py_compile`).
- Inline JavaScript syntax: passed (`node --check`).
- Employee and Manager messaging UI sections are present; HTML parsing found no duplicate IDs.
- Messaging API route/model/view wiring and participant-only access guard were statically verified.
- Automated messaging and real-time course-notification API tests were added; they still need to be run with Django/Channels installed.
- Sign-out flow static assertions: passed (workspace shell toggling, CSRF header, logout response and session confirmation).
- Archive integrity: checked after packaging.

## Checks requiring a local Django environment
This build environment did not have Django installed and could not access the package index. After installing `requirements.txt`, run:

```bash
python manage.py makemigrations training
python manage.py migrate
python manage.py seed_demo
python manage.py check
python manage.py test training.tests
python manage.py runserver
```

Then verify login as each demo role, employee registration, course assignment, quiz completion, feedback, certificate approval, notification read state, HR-to-Manager and Manager-to-Employee real-time notifications, AI recommendations, and Employee-to-Manager messaging (start a Training Request/Training Issue/General Question, manager inbox, replies, and conversation privacy). Run `python manage.py test training.tests` for the messaging permission/lifecycle tests.

## Important distinction
The original visual analytics charts and DFD puzzle ordering remain client-side presentation interactions. Puzzle XP/badge award is persisted, but the puzzle's current ordering itself is not stored as a server record. Password recovery is intentionally HR-assisted rather than an insecure username-only reset.


## Real-time notification verification

1. Install the updated requirements (Channels and Daphne are now included).
2. Run migrations and start the app with `python manage.py runserver`.
3. Sign in as HR (`shumaiya`) in one browser and Manager (`tanvir`) in another browser/session.
4. Create a course as HR. The Manager should receive a toast and an unread notification immediately without refreshing.
5. Sign in as Employee (`sohan`) in another browser/session. Assign the new course to `sohan` as Manager. The Employee should receive an immediate toast and notification badge update.
6. Confirm the notifications remain in the notification modal after a page reload.

The local default channel layer is in-memory and is intended for a single-process local demo. Use Redis via `REDIS_URL` when deploying multiple ASGI workers.
