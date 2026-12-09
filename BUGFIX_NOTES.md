# Bug-fix and hosting notes

## Fixed: security
- **Quiz answer key leaked to the browser.** `module_data` sent `answer` with every question. Only question text and options are sent now.
- **Stored XSS.** Module titles, descriptions, feedback comments, employee names, certificate fields and task titles were inserted into `innerHTML` without escaping. All of them are escaped now.
- **Task hijacking.** A Manager could pass a `task_id` and overwrite another employee's task. The task ID is built on the server now.
- **Unsafe usernames.** Registration accepted quotes and HTML in usernames, which break the inline `onclick` handlers. Usernames are restricted to `[a-z0-9_.@+-]`, 3-40 characters.
- **Insecure defaults.** `DEBUG` was on, `SECRET_KEY` had a public fallback, and `ALLOWED_HOSTS` contained `*`. DEBUG is off by default now, the secret key is required when DEBUG is off, and hosts come from `DJANGO_ALLOWED_HOSTS`.
- **Demo password in the page.** The login form pre-filled `1234Demo!` and the JavaScript state held `'1234'`. The pre-fill appears only with DEBUG on, and the JavaScript copies were removed.
- **Admin-created users could not sign in.** The admin used a plain ModelAdmin, so passwords were saved unhashed. It now uses Django's UserAdmin.

## Fixed: game and progress logic
- **Quiz XP farming.** Every passing submission added +150 marks, +10 progress and +18 skill points. Rewards are granted only on the first completion now.
- **Certificate without the quiz.** Pressing "Mark Done" on a task marked the course Completed, which made a certificate possible. Task completion now only moves the course to In Progress. The quiz still completes it.
- **Pre-selected quiz answer.** Option 1 was pre-selected, and it was the correct answer in every demo quiz, so an unanswered quiz could pass. Nothing is pre-selected now, and every question must be answered before submitting.
- **Overdue alert dedupe.** A substring check could suppress alerts (`TSK-1-M101` matched `TSK-1-M1011`). The check matches the full ID now.
- **HR "Issue Certificate"** always used module M101. It now uses the employee's most recently completed course.
- **Dates** use the Asia/Dhaka local date (`timezone.localdate()`).
- **Skill-gap bars** replaced a real score of 0 with invented numbers (`|| 74`). Only a missing value falls back to 0 now.
- **Switching users** kept the previous user's notification WebSocket. It reconnects for the new user now.
- **Chart.js CDN failure** stopped the whole UI from rendering. The charts are skipped in that case.
- **Register form** offered Manager/HR, which the server always rejected. Only Employee is offered now.

## Fixed: validation
- Module IDs: 2-9 characters, `A-Z0-9_-`, uppercase. The limit keeps derived IDs (task, certificate, quiz) inside their database column sizes.
- Module level must be Beginner, Intermediate or Advanced. Title max 180 characters. Feedback max 2000 characters.
- Malformed JSON shapes (lists, numbers where text is expected) return 400 instead of a 500 error.
- Passwords go through Django's password validators. Emails are validated.

## Hosting additions
- `whitenoise` serves static files and the Django admin CSS when DEBUG is off.
- `DATABASE_URL` is supported. `psycopg[binary]` is in requirements.
- `Procfile` runs Daphne (ASGI), which the WebSocket notifications need.
- `DEMO_PASSWORD` sets the password used by `seed_demo`.
- Secure session and CSRF cookies are enabled when DEBUG is off. Proxy HTTPS headers are trusted.

## Behaviour changes to know about
- Run locally with `export DJANGO_DEBUG=1` (the README shows this). Without it, the app needs `DJANGO_SECRET_KEY`.
- "Mark Done" on a task no longer completes the course. The quiz is required for the course and its certificate.
- Re-submitting a passed quiz no longer gives points again.
- Module IDs are limited to 9 characters. The test suite uses `RT-1` and `RT-2`.
- HR "Issue Certificate" picks the latest completed course instead of M101.

## Known issues not fixed (decisions for the team)
1. **Migrations are missing.** Run `python manage.py makemigrations training` and commit `training/migrations/0001_initial.py` before the first deploy.
2. **Hidden bonus module M999** is not really hidden. Its content is in the bootstrap and modules API for every user, and the "unlock" is a client-side toggle. Gate it on the server if it must stay secret.
3. **Quiz answers are guessable.** The demo quizzes always put the correct answer first, and HR-created modules use the content snippet as the correct answer. Shuffle options or write real questions.
4. **Dashboard statistics are demo values.** Completion rates, the doughnut chart, "learners", "hours learned", the "+15%" AI tip and the "Expiring Soon" badges are hard-coded and not from the database.
5. **AI recommendations use fixed inputs.** `avg_rating=4.8` and `popularity_score=90` are the same for every module, so real ratings do not affect ranking.
6. **No login rate limiting.** Add `django-axes` or a similar throttle before a public launch.
7. **Managers and HR can read any user's notifications** through `/api/dashboard/<username>/`.
8. **External CDNs.** The page loads Tailwind's play CDN, Chart.js and Google Fonts from the internet. For production, build Tailwind CSS and self-host the assets.
9. **`database/schema.sql` does not match the Django models** (table names, and the `notifications.type` CHECK lacks `New Course`). It is a reference document only. Do not load it into the hosted database.
10. **`java_oop/SkillTrackApp.java`** is a separate console demo with plaintext passwords. It is not connected to the web app.
11. **Module save/update.** The "Save / Update" button can only create modules. Existing IDs return 409.
12. **Decorative buttons.** The theme buttons (1-5) do nothing, and "Shuffle Steps" reverses the list.
13. **SQLite on free hosts** is lost on redeploy. Use PostgreSQL.
14. **`api_recommendations` and `api_bootstrap`** run one query per user (N+1). Fine for a classroom-sized dataset.

## Verification done in this environment
- All Python files compile (`py_compile`), and a static lint found no undefined or unused names.
- The inline JavaScript passes `node --check`. Every `onclick` handler exists, there are no duplicate IDs, and every `getElementById` target exists.
- `javac` compiles `SkillTrackApp.java`, and `--demo` runs.
- **Not run:** Django, Channels and Daphne are not installed here, so `manage.py check`, `migrate` and `test` were not executed. Run them locally (steps in README) before deploying.

## Round 3: remaining items fixed (nothing removed)

- **Theme buttons (1-5):** now a visible colour picker in the header (Indigo, Emerald, Rose, Amber, Violet). The choice is saved in the browser.
- **Shuffle Steps:** now a real shuffle (it used to reverse the list). The order is never left solved.
- **Save / Update course (HR):** saving an existing Module ID updates the course. The response says `created` or `updated`.
- **AI Mentor:** built from the user's real skill gaps, recommendations, deadlines and stage. The fake "+15%" text is gone. It is rule-based, not an LLM.
- **Forgot password:** sends a request to HR (a notification in the HR's bell). HR presses "Reset Password" in Management > Team and gets a one-time temporary password. A signed-in user can also use the new key button (🔑) to change their password.
- **Hidden Masterclass (M999):** locked by the server. It unlocks at 400 XP (the button already said so) and is hidden from the API until then.
- **AI-Picked and Trending filters:** AI-Picked shows the engine's recommendations for the user. Trending shows the two most-enrolled courses. Both are computed by the server.
- **Leaderboard:** lists every employee's name and points (top 20), not only the signed-in user.
- **Fake statistics replaced with live values:** learners, completion rate per course, average rating (shows "No ratings yet" until feedback exists), task status chart, "Expiring Soon" (an open task due within 7 days), and hours learned.
- **Hours learned:** measured while a lesson or quiz is open. Stored in `Enrollment.seconds_spent`.
- **Recommendation rating and popularity:** use real feedback and enrolment counts, not constants.

Migration needed: a new `Enrollment.seconds_spent` field. Run `python manage.py makemigrations training` again (or commit the new migration file), then `migrate`.

## Round 4: team, approvals, course and quiz administration

- **Manager and team:** each employee has a manager (`User.manager`, set by HR). A manager sees only their own team, assigns training only to them, completes and scans overdue tasks only for them, and sees only their team's certificates. HR sees everyone.
- **Employee sign-up approval:** self-registration creates a pending account. The user cannot sign in until HR approves it. HR can reject a pending sign-up (which deletes the account), or deactivate and reactivate any account.
- **HR creates accounts:** HR can create Employee or Manager accounts directly in Management > Employee Administration. Accounts are active immediately.
- **Sign-in throttle:** five wrong passwords from one client for one username block further attempts for 15 minutes.
- **Training requests:** the employee's manager can approve (assigns the chosen course with a deadline and a note) or decline (sends a note). A request can be decided once. The employee gets a notification and a reply in the conversation.
- **Course administration (HR):** edit an existing course, archive or restore it (archived courses are hidden from employees and from new assignments), and delete a course if it has never been used.
- **Quiz builder (HR):** any number of questions (1-20), 2-6 options each, and one marked correct answer per question. Answers are checked by the server. The answer key is never sent to employees.
- **Certificate verification:** `/verify/<certificate id>/` is a public page. It shows whether the certificate is valid, pending, or not found, plus the recipient, course and date.
- **Change password:** every signed-in user can change their own password (the 🔑 button).

Migration needed: `User.manager`, `Module.is_archived`, `Conversation.request_status`. Run `python manage.py makemigrations training` and then `migrate`. Demo data assigns Sohan to Tanvir's team.

## Round 5: profile page and profile photo

- **My Profile page** (👤 in the sidebar, or click the avatar in the header). Everyone can see their own details, learning summary, badges and certificates.
- **Edit details:** you can change your own name, email and department. HR can edit anyone's details and set the employee ID. Managers view their team members in read-only mode (the Profile link in the team table).
- **Profile photo:** upload JPEG, PNG or WebP up to 2 MB. Every upload is decoded with Pillow, checked, cropped to 256 × 256 and saved as JPEG in the database, so it survives redeploys on hosts with an ephemeral disk. EXIF metadata is removed. Remove the photo at any time.
- Photos appear in the header avatar and on the profile page. Other pages still use initials.
- The profile API is `GET/POST /api/profile/<username>/`, `POST /api/profile/<username>/avatar/`, `POST /api/profile/<username>/avatar/remove/`, and the image is served at `/avatar/<username>/`.

Migration needed: `User.employee_id` (new), `User.avatar_updated_at` and `ProfilePhoto` (if your local database predates them). Run `makemigrations training` and then `migrate`.

## Round 6: live updates

- **Notifications** arrive over WebSocket (`/ws/notifications/`) and show a toast and badge.
- **Data now refreshes too.** A notification, a 30-second timer, or returning to the tab reloads the dashboard, tasks, team and messages. Refreshing is skipped while the user is typing or a dialog is open, so forms are not reset.
- **Failures are logged.** A failed push is written to the terminal (`Could not push notification ...`). A refused WebSocket says why (`Notification socket refused ...`). A successful connection is logged too (`Notification socket connected for <user>`), so you can see real-time working.

## Round 7: bug audit fixes

- **Sign-in throttle bypass:** the client address now comes from the last entry of `X-Forwarded-For` (the one the proxy adds). The first entry can be typed by the client.
- **Profile photo access:** `/avatar/<username>/` now follows profile rules. Employees see only their own photo, managers see their team, HR sees everyone. Others get a 404, so usernames are not revealed.

## Known issues still open

- Hosting: migrations are not committed yet; the test suite has not been run in a real Django environment.
- Demo password `1234Demo!` is public knowledge. Do not seed demo accounts on a public site.
- Leaderboard shows every employee's name and points.
- Self-registration has no captcha, so spam accounts can be created (they stay pending until HR rejects them).
- The sign-in throttle lives in memory, so it works for one process only.
- Auto-generated quiz questions and the demo quizzes always put the correct answer first.
- Editing a course resets its skill tag to the category.
- The overdue scan runs only when Manager or HR presses the button.
- Feedback "Remove" buttons are shown to everyone; users who did not write the feedback get a 403.
- Every 30-second refresh runs one query per user (N+1). This is fine for a classroom, slow for hundreds of users.
- `database/schema.sql` does not match the Django models. Do not load it into the hosted database.
- Java demo (`java_oop/`): passwords are stored in plain text, and the console crashes at end-of-input.
- Tailwind play CDN is for development only.

## Round 8: re-check after the team rule

- Two tests assigned training to employees who had no manager. After the team rule was added, they would fail. The tests now set the team manager. The code was correct.
- Every URL the front end calls matches a Django route (42 unique paths checked).
- Every front-end call uses a method that the matching view accepts (79 calls checked).
- Request body keys sent by the front end match the keys the views read.
- The test suite has 42 test methods. They have not been run in a real Django environment yet.

## Round 9: profile photo upload

- **Large phone photos now work.** Before, anything over 2 MB was rejected, and most phone photos are 3-8 MB. The browser now accepts photos up to 25 MB, crops them to a 256 × 256 square, and sends a small JPEG. The server still checks every upload with Pillow.
- Checked with real images: PNG (RGB and RGBA), JPEG (3000×4000, EXIF-rotated), WebP, and a tiny 16×16 PNG are accepted. A GIF, a plain text file, an empty file, a truncated JPEG, and a file over 2 MB are rejected with a clear message.
- HEIC photos (the iPhone default) are not decoded by browsers other than Safari. Those users should pick a JPEG, or take a screenshot.
