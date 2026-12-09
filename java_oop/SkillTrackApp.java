import java.util.*;
import java.text.SimpleDateFormat;

/**
 * SkillTrack-Z: AI-Driven Corporate Training Companion
 * Course: SE331 - Software Engineering Design Capstone Project
 * Group-03: Hasanul Islam Sohan (232-35-583), Tanvir Hossain (232-35-118), Shumaiya Shemu (232-35-695)
 * Exact implementation of Section 4.5 Class Diagram
 */

// ==================== ENTITIES ====================

class Badge {
    private String title;
    private Date awardedAt;

    public Badge(String title) {
        this.title = title;
        this.awardedAt = new Date();
    }

    public String getTitle() { return title; }

    @Override
    public String toString() {
        return "🏅 Badge[" + title + "]";
    }
}

class Quiz {
    private String id;
    private String title;
    private int totalQuestions;

    public Quiz(String id, String title, int totalQuestions) {
        this.id = id;
        this.title = title;
        this.totalQuestions = totalQuestions;
    }

    public String getId() { return id; }
    public String getTitle() { return title; }
    public int getTotalQuestions() { return totalQuestions; }

    @Override
    public String toString() {
        return "Quiz[" + id + ": " + title + " (" + totalQuestions + " Qs)]";
    }
}

class Task {
    private String id;
    private String description;
    private Date deadline;
    private String assignedUsername;
    private boolean completed;

    public Task(String id, String description) {
        this.id = id;
        this.description = description;
        Calendar cal = Calendar.getInstance();
        cal.add(Calendar.DAY_OF_MONTH, 7);
        this.deadline = cal.getTime();
        this.completed = false;
    }

    public Task(String id, String description, Date deadline, String assignedUsername) {
        this.id = id;
        this.description = description;
        this.deadline = deadline;
        this.assignedUsername = assignedUsername;
        this.completed = false;
    }

    public String getId() { return id; }
    public String getDescription() { return description; }
    public Date getDeadline() { return deadline; }
    public String getAssignedUsername() { return assignedUsername; }
    public boolean isCompleted() { return completed; }
    public void setCompleted(boolean completed) { this.completed = completed; }

    @Override
    public String toString() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd");
        return "Task[" + id + ": " + description + " | Due: " + sdf.format(deadline) +
               " | User: " + (assignedUsername != null ? assignedUsername : "All") +
               " | Done: " + completed + "]";
    }
}

class Module {
    private String id;
    private String title;
    private String level; // Beginner, Intermediate, Advanced
    private String content;
    private Quiz quiz;
    private Task task;

    public Module(String id, String title, String level, String content) {
        this.id = id;
        this.title = title;
        this.level = level;
        this.content = content;
    }

    public String getId() { return id; }
    public String getTitle() { return title; }
    public String getLevel() { return level; }
    public String getContent() { return content; }
    public void setTitle(String title) { this.title = title; }
    public void setLevel(String level) { this.level = level; }
    public void setContent(String content) { this.content = content; }
    public Quiz getQuiz() { return quiz; }
    public void setQuiz(Quiz quiz) { this.quiz = quiz; }
    public Task getTask() { return task; }
    public void setTask(Task task) { this.task = task; }

    @Override
    public String toString() {
        return String.format("[%s] %s (%s) - %s", id, title, level, content);
    }
}

class Feedback {
    private String employee;
    private String module;
    private int rating;
    private String comment;

    public Feedback(String employee, String module, int rating, String comment) {
        this.employee = employee;
        this.module = module;
        this.rating = rating;
        this.comment = comment;
    }

    public String getEmployee() { return employee; }
    public String getModule() { return module; }
    public int getRating() { return rating; }
    public String getComment() { return comment; }

    @Override
    public String toString() {
        return "★".repeat(Math.max(1, rating)) + " (" + rating + "/5) by " + employee + " on [" + module + "]: \"" + comment + "\"";
    }
}

class Certificate {
    private String employeeName;
    private String moduleTitle;
    private String status; // Verified / Approved by HR
    private Date issuedAt;

    public Certificate(String employeeName, String moduleTitle) {
        this.employeeName = employeeName;
        this.moduleTitle = moduleTitle;
        this.status = "Approved";
        this.issuedAt = new Date();
    }

    public String getEmployeeName() { return employeeName; }
    public String getModuleTitle() { return moduleTitle; }

    @Override
    public String toString() {
        SimpleDateFormat sdf = new SimpleDateFormat("yyyy-MM-dd");
        return "📜 Certificate [Recipient: " + employeeName + " | Module: " + moduleTitle + " | Status: " + status + " | Issued: " + sdf.format(issuedAt) + "]";
    }
}

// ==================== USER HIERARCHY ====================

abstract class User {
    protected String username;
    protected String name;
    protected String role;
    protected String password;
    protected List<String> notifications = new ArrayList<>();

    public User(String username, String name, String role, String password) {
        this.username = username;
        this.name = name;
        this.role = role;
        this.password = password;
    }

    public String getUsername() { return username; }
    public String getName() { return name; }
    public String getRole() { return role; }
    public String getPassword() { return password; }
    public void setPassword(String password) { this.password = password; }
    public List<String> getNotifications() { return notifications; }

    public abstract void showDashboard(Scanner sc);
}

class Employee extends User {
    private int progressPercent;
    private int marks;
    private List<String> enrolledModuleIds;
    private Set<String> completedModuleIds = new HashSet<>();
    private List<Badge> badges;

    public Employee(String username, String name, String password) {
        super(username, name, "Employee", password);
        this.progressPercent = 0;
        this.marks = 0;
        this.enrolledModuleIds = new ArrayList<>();
        this.badges = new ArrayList<>();
    }

    public int getProgressPercent() { return progressPercent; }
    public void setProgressPercent(int progressPercent) { this.progressPercent = Math.min(100, progressPercent); }
    public int getMarks() { return marks; }
    public void addMarks(int pts) { this.marks += pts; }
    public List<String> getEnrolledModuleIds() { return enrolledModuleIds; }
    public List<Badge> getBadges() { return badges; }

    public void awardBadge(Badge b) {
        for (Badge existing : badges) {
            if (existing.getTitle().equalsIgnoreCase(b.getTitle())) return;
        }
        badges.add(b);
        NotificationService.send(this, "You earned a new badge: " + b.getTitle());
    }

    public String getMilestone() {
        if (progressPercent >= 75) return "Advanced";
        if (progressPercent >= 40) return "Intermediate";
        return "Beginner";
    }

    public void viewProgress() {
        System.out.println("\n--- 📈 Learning Progress & Milestone Tracker ---");
        System.out.println("Employee      : " + name + " (@" + username + ")");
        System.out.println("Progress      : " + progressPercent + "%");
        System.out.println("Current Stage : " + getMilestone() + " [Beginner -> Intermediate -> Advanced]");
        System.out.println("Total Points  : " + marks + " XP");
        System.out.println("Badges Earned : " + (badges.isEmpty() ? "None yet" : badges));
        System.out.println("Enrolled IDs  : " + enrolledModuleIds);
    }

    public void modulePage(Scanner sc) {
        System.out.println("\n--- 📚 Available & Enrolled Training Modules ---");
        for (Module m : SystemStore.modules) {
            boolean enrolled = enrolledModuleIds.contains(m.getId());
            System.out.println(m + (enrolled ? " [ENROLLED]" : ""));
        }
        System.out.print("Enter Module ID to enroll/complete (or 0 to go back): ");
        String mid = sc.nextLine().trim();
        if (mid.equals("0")) return;
        Module m = SystemStore.findModule(mid);
        if (m == null) {
            System.out.println("Module not found.");
            return;
        }
        if (!enrolledModuleIds.contains(mid)) {
            enrolledModuleIds.add(mid);
            System.out.println("Enrolled in: " + m.getTitle());
        }
        System.out.println("Studying Content: " + m.getContent());
        if (m.getQuiz() != null) {
            System.out.println("Taking Quiz: " + m.getQuiz().getTitle() + " (" + m.getQuiz().getTotalQuestions() + " questions)");
        }
        // XP and progress are awarded only the first time a module is completed (no farming by repeating it).
        if (!completedModuleIds.add(mid)) {
            System.out.println("Module already completed. No additional XP awarded.");
            return;
        }
        this.progressPercent = Math.min(100, this.progressPercent + 35);
        this.marks += 150;
        System.out.println("✅ Module & Quiz Completed! +150 XP | Overall Progress: " + this.progressPercent + "%");

        if (this.progressPercent >= 35) awardBadge(new Badge("Fast Starter"));
        if (this.progressPercent >= 70) awardBadge(new Badge("Skill Master"));
        if (this.progressPercent >= 100) awardBadge(new Badge("Apex Legend - Hidden Content Unlocked"));
    }

    public void giveFeedback(Scanner sc) {
        System.out.print("Enter Module ID for Feedback: ");
        String mid = sc.nextLine().trim();
        Module m = SystemStore.findModule(mid);
        if (m == null) {
            System.out.println("Module not found.");
            return;
        }
        System.out.print("Enter Rating (1-5): ");
        int rating = 5;
        try { rating = Integer.parseInt(sc.nextLine().trim()); } catch (Exception ignored) {}
        System.out.print("Enter Comment: ");
        String comment = sc.nextLine().trim();
        Feedback fb = new Feedback(this.name, m.getTitle(), rating, comment);
        SystemStore.feedbacks.add(fb);
        System.out.println("✅ Feedback submitted: " + fb);
    }

    @Override
    public void showDashboard(Scanner sc) {
        while (true) {
            System.out.println("\n==============================================");
            System.out.println("👨‍💻 EMPLOYEE DASHBOARD - Welcome, " + name);
            System.out.println("Stage: " + getMilestone() + " | Progress: " + progressPercent + "% | XP: " + marks);
            System.out.println("==============================================");
            System.out.println("1. View AI-Based Recommendations");
            System.out.println("2. Enroll & Complete Modules / Quizzes");
            System.out.println("3. View Progress & Milestone Tracker");
            System.out.println("4. Gamification & Unlock Hidden Masterclass");
            System.out.println("5. Submit Feedback & Rating");
            System.out.println("6. View My Certificates & Notifications (" + notifications.size() + ")");
            System.out.println("0. Logout");
            System.out.print("Select option: ");
            String choice = sc.nextLine().trim();
            if (choice.equals("0")) break;
            switch (choice) {
                case "1":
                    System.out.println("\n🤖 AI-Recommended Modules for Your Skill Gap (" + getMilestone() + "):");
                    for (Module m : SystemStore.modules) {
                        if (!enrolledModuleIds.contains(m.getId())) {
                            System.out.println(" -> Recommended: " + m);
                        }
                    }
                    break;
                case "2":
                    modulePage(sc);
                    break;
                case "3":
                    viewProgress();
                    break;
                case "4":
                    System.out.println("\n--- 🎮 Gamification Center ---");
                    System.out.println("Current XP: " + marks + " | Badges: " + badges);
                    if (marks >= 300) {
                        System.out.println("🔓 UNLOCKED HIDDEN CONTENT: [Executive AI Architecture & System Design Masterclass]");
                    } else {
                        System.out.println("🔒 Need " + (300 - marks) + " more XP to unlock Hidden Executive Masterclass.");
                    }
                    break;
                case "5":
                    giveFeedback(sc);
                    break;
                case "6":
                    System.out.println("\n--- 🔔 Notifications ---");
                    for (String n : notifications) System.out.println(" - " + n);
                    System.out.println("\n--- 📜 Earned Certificates ---");
                    for (Certificate c : SystemStore.certificates) {
                        if (c.getEmployeeName().equalsIgnoreCase(this.name)) System.out.println(" - " + c);
                    }
                    break;
            }
        }
    }
}

class Manager extends User {
    public Manager(String username, String name, String password) {
        super(username, name, "Manager", password);
    }

    public void viewEmployees() {
        System.out.println("\n--- 👥 Team Skill & Progress Overview ---");
        for (User u : SystemStore.users) {
            if (u instanceof Employee) {
                Employee e = (Employee) u;
                System.out.printf(" - %s (@%s) | Progress: %d%% | Stage: %s | XP: %d%n",
                        e.getName(), e.getUsername(), e.getProgressPercent(), e.getMilestone(), e.getMarks());
            }
        }
    }

    public void assignTask(Scanner sc) {
        System.out.print("Enter Employee Username (or 'ALL'): ");
        String target = sc.nextLine().trim();
        System.out.print("Enter Task ID (e.g., T105): ");
        String tid = sc.nextLine().trim();
        System.out.print("Enter Task / Module Description: ");
        String desc = sc.nextLine().trim();
        Task t = new Task(tid, desc, new Date(System.currentTimeMillis() + 86400000L * 5), target);
        SystemStore.tasks.add(t);
        for (User u : SystemStore.users) {
            if (u instanceof Employee && (target.equalsIgnoreCase("ALL") || u.getUsername().equalsIgnoreCase(target))) {
                NotificationService.send(u, "New Task Assigned by Manager " + this.name + ": " + desc);
            }
        }
        System.out.println("✅ Task assigned and employee notified!");
    }

    public void removeTask(Scanner sc) {
        System.out.print("Enter Task ID to remove: ");
        String tid = sc.nextLine().trim();
        SystemStore.tasks.removeIf(t -> t.getId().equalsIgnoreCase(tid));
        System.out.println("✅ Task " + tid + " removed.");
    }

    public void recommendTraining(Scanner sc) {
        System.out.print("Enter Employee Username: ");
        String uname = sc.nextLine().trim();
        User u = SystemStore.findUser(uname);
        if (u instanceof Employee) {
            System.out.print("Enter Recommended Module ID: ");
            String mid = sc.nextLine().trim();
            Module m = SystemStore.findModule(mid);
            if (m != null) {
                NotificationService.send(u, "Manager " + name + " recommended module: " + m.getTitle());
                System.out.println("✅ Recommendation sent to " + u.getName());
            }
        }
    }

    public void assignQuizForAll(Scanner sc) {
        System.out.print("Enter Module ID to attach Quiz for all: ");
        String mid = sc.nextLine().trim();
        Module m = SystemStore.findModule(mid);
        if (m != null) {
            System.out.print("Enter Quiz Title: ");
            String qTitle = sc.nextLine().trim();
            m.setQuiz(new Quiz("Q-" + mid, qTitle, 10));
            for (User u : SystemStore.users) {
                if (u instanceof Employee) {
                    NotificationService.send(u, "Mandatory Quiz assigned for module " + m.getTitle() + ": " + qTitle);
                }
            }
            System.out.println("✅ Quiz assigned to all employees!");
        }
    }

    public void checkOverdueAlerts() {
        NotificationService.checkOverdueTasks();
    }

    @Override
    public void showDashboard(Scanner sc) {
        while (true) {
            System.out.println("\n==============================================");
            System.out.println("📊 MANAGER DASHBOARD - Welcome, " + name);
            System.out.println("==============================================");
            System.out.println("1. View Team Progress & Skill Gap Analytics");
            System.out.println("2. Assign Module / Task to Employee");
            System.out.println("3. Remove Task");
            System.out.println("4. Send AI/Manager Training Recommendation");
            System.out.println("5. Assign Quiz for All Employees");
            System.out.println("6. Scan & Trigger Overdue Alerts");
            System.out.println("0. Logout");
            System.out.print("Select option: ");
            String choice = sc.nextLine().trim();
            if (choice.equals("0")) break;
            switch (choice) {
                case "1": viewEmployees(); break;
                case "2": assignTask(sc); break;
                case "3": removeTask(sc); break;
                case "4": recommendTraining(sc); break;
                case "5": assignQuizForAll(sc); break;
                case "6": checkOverdueAlerts(); break;
            }
        }
    }
}

class HR extends User {
    public HR(String username, String name, String password) {
        super(username, name, "HR", password);
    }

    public void viewEmployeeInfo() {
        System.out.println("\n--- 🏢 Company-Wide Employee Training Records ---");
        for (User u : SystemStore.users) {
            if (u instanceof Employee) {
                Employee e = (Employee) u;
                System.out.println("Employee: " + e.getName() + " | Progress: " + e.getProgressPercent() + "% | Stage: " + e.getMilestone() + " | Badges: " + e.getBadges().size());
            }
        }
    }

    public void uploadModule(Scanner sc) {
        System.out.print("Enter New Module ID (e.g., M105): ");
        String id = sc.nextLine().trim();
        System.out.print("Enter Module Title: ");
        String title = sc.nextLine().trim();
        System.out.print("Enter Level (Beginner/Intermediate/Advanced): ");
        String level = sc.nextLine().trim();
        System.out.print("Enter Module Content Summary: ");
        String content = sc.nextLine().trim();
        SystemStore.modules.add(new Module(id, title, level, content));
        System.out.println("✅ New Module Uploaded to Repository!");
    }

    public void editModule(Scanner sc) {
        System.out.print("Enter Module ID to Edit: ");
        String id = sc.nextLine().trim();
        Module m = SystemStore.findModule(id);
        if (m == null) {
            System.out.println("Module not found.");
            return;
        }
        System.out.print("Enter Updated Title (" + m.getTitle() + "): ");
        String title = sc.nextLine().trim();
        if (!title.isEmpty()) m.setTitle(title);
        System.out.println("✅ Module updated: " + m);
    }

    public void generateCertificate(Scanner sc) {
        System.out.print("Enter Employee Username for Certification: ");
        String uname = sc.nextLine().trim();
        User u = SystemStore.findUser(uname);
        if (!(u instanceof Employee)) {
            System.out.println("Employee not found.");
            return;
        }
        System.out.print("Enter Completed Module Title: ");
        String mtitle = sc.nextLine().trim();
        Certificate cert = new Certificate(u.getName(), mtitle);
        SystemStore.certificates.add(cert);
        NotificationService.send(u, "HR issued your official certificate for: " + mtitle);
        System.out.println("✅ Certificate verified & issued: " + cert);
    }

    public void viewFeedback() {
        System.out.println("\n--- 💬 Employee Module Feedback & Ratings ---");
        for (Feedback f : SystemStore.feedbacks) {
            System.out.println(" - " + f);
        }
    }

    @Override
    public void showDashboard(Scanner sc) {
        while (true) {
            System.out.println("\n==============================================");
            System.out.println("🛡️ HR / ADMIN DASHBOARD - Welcome, " + name);
            System.out.println("==============================================");
            System.out.println("1. View Company-Wide Employee Records");
            System.out.println("2. Upload New Training Module (Content Management)");
            System.out.println("3. Edit Existing Training Module");
            System.out.println("4. Verify & Issue Employee Certificate");
            System.out.println("5. View Employee Feedback & Ratings");
            System.out.println("0. Logout");
            System.out.print("Select option: ");
            String choice = sc.nextLine().trim();
            if (choice.equals("0")) break;
            switch (choice) {
                case "1": viewEmployeeInfo(); break;
                case "2": uploadModule(sc); break;
                case "3": editModule(sc); break;
                case "4": generateCertificate(sc); break;
                case "5": viewFeedback(); break;
            }
        }
    }
}

// ==================== SERVICES & STORE ====================

class NotificationService {
    public static void send(User u, String msg) {
        u.getNotifications().add(msg);
        System.out.println("🔔 [Notification -> " + u.getName() + "]: " + msg);
    }

    public static void checkOverdueTasks() {
        System.out.println("\n--- ⏰ Scanning Stored Deadlines for Overdue Tasks ---");
        Date now = new Date();
        boolean found = false;
        for (Task t : SystemStore.tasks) {
            if (!t.isCompleted() && t.getDeadline().before(now)) {
                found = true;
                System.out.println("⚠️ OVERDUE ALERT: " + t);
                User u = SystemStore.findUser(t.getAssignedUsername());
                if (u != null) {
                    send(u, "OVERDUE ALERT: Task '" + t.getDescription() + "' passed its deadline!");
                }
            }
        }
        if (!found) {
            System.out.println("✅ All tasks are within deadline.");
        }
    }
}

class AuthService {
    public static User login(String role, String username, String password) {
        User u = SystemStore.findUser(username);
        if (u != null && u.getRole().equalsIgnoreCase(role) && u.getPassword().equals(password)) {
            return u;
        }
        return null;
    }

    public static User signUp(String role, String username, String name, String password) {
        if (!role.equalsIgnoreCase("Employee")) {
            System.out.println("❌ Self-registration is limited to Employee accounts.");
            return null;
        }
        if (SystemStore.findUser(username) != null) {
            System.out.println("❌ Username already exists!");
            return null;
        }
        User newUser = new Employee(username, name, password);
        SystemStore.users.add(newUser);
        return newUser;
    }
}

class SystemStore {
    public static List<User> users = new ArrayList<>();
    public static List<Module> modules = new ArrayList<>();
    public static List<Task> tasks = new ArrayList<>();
    public static List<Certificate> certificates = new ArrayList<>();
    public static List<Feedback> feedbacks = new ArrayList<>();

    public static User findUser(String username) {
        for (User u : users) {
            if (u.getUsername().equalsIgnoreCase(username)) return u;
        }
        return null;
    }

    public static Module findModule(String id) {
        for (Module m : modules) {
            if (m.getId().equalsIgnoreCase(id)) return m;
        }
        return null;
    }

    public static void seed() {
        Employee emp1 = new Employee("sohan", "Hasanul Islam Sohan", "1234");
        emp1.setProgressPercent(72);
        emp1.addMarks(340);
        emp1.getEnrolledModuleIds().add("M101");
        emp1.getEnrolledModuleIds().add("M102");
        emp1.awardBadge(new Badge("Fast Starter"));
        emp1.awardBadge(new Badge("AI Explorer"));

        Manager mgr1 = new Manager("tanvir", "Tanvir Hossain", "1234");
        HR hr1 = new HR("shumaiya", "Shumaiya Shemu", "1234");

        users.add(emp1);
        users.add(mgr1);
        users.add(hr1);

        Module m1 = new Module("M101", "Spring Boot & Microservices Architecture", "Intermediate", "REST APIs, Spring Security, JPA, and Service Registry.");
        m1.setQuiz(new Quiz("Q101", "Spring Boot Core Assessment", 10));

        Module m2 = new Module("M102", "Applied AI & Prompt Engineering for Enterprise", "Advanced", "LLM fine-tuning, RAG pipelines, and AI safety compliance.");
        m2.setQuiz(new Quiz("Q102", "Enterprise AI Mastery Quiz", 10));

        Module m3 = new Module("M103", "PostgreSQL Performance & Indexing", "Beginner", "Relational schema design, B-Tree indexing, and query optimization.");
        m3.setQuiz(new Quiz("Q103", "SQL Optimization Quiz", 8));

        modules.add(m1);
        modules.add(m2);
        modules.add(m3);

        // Overdue task example
        tasks.add(new Task("T101", "Complete Security Compliance Assessment", new Date(System.currentTimeMillis() - 86400000L * 2), "sohan"));
        tasks.add(new Task("T102", "Submit Spring Boot Capstone Lab", new Date(System.currentTimeMillis() + 86400000L * 5), "sohan"));

        certificates.add(new Certificate("Hasanul Islam Sohan", "Spring Boot & Microservices Architecture"));
        feedbacks.add(new Feedback("Hasanul Islam Sohan", "Spring Boot & Microservices Architecture", 5, "Very practical hands-on microservices examples!"));
    }
}

public class SkillTrackApp {
    public static void main(String[] args) {
        SystemStore.seed();
        if (args.length > 0 && args[0].equalsIgnoreCase("--demo")) {
            System.out.println("=== SkillTrack-Z Automated Verification Demo ===");
            System.out.println("Loaded Users: " + SystemStore.users.size());
            System.out.println("Loaded Modules: " + SystemStore.modules.size());
            Employee e = (Employee) SystemStore.findUser("sohan");
            e.viewProgress();
            NotificationService.checkOverdueTasks();
            System.out.println("Certificates: " + SystemStore.certificates);
            System.out.println("Feedbacks: " + SystemStore.feedbacks);
            System.out.println("=== Demo Verification Completed Successfully ===");
            return;
        }

        Scanner sc = new Scanner(System.in);
        while (true) {
            System.out.println("\n==============================================");
            System.out.println("   🚀 SKILLTRACK-Z: AI TRAINING COMPANION");
            System.out.println("==============================================");
            System.out.println("1. Login (Employee / Manager / HR)");
            System.out.println("2. Register New Account");
            System.out.println("0. Exit");
            System.out.print("Choose option: ");
            if (!sc.hasNextLine()) break;
            String op = sc.nextLine().trim();
            if (op.equals("0")) break;
            if (op.equals("1")) {
                System.out.print("Role (Employee/Manager/HR): ");
                String role = sc.nextLine().trim();
                System.out.print("Username: ");
                String uname = sc.nextLine().trim();
                System.out.print("Password: ");
                String pass = sc.nextLine().trim();
                User u = AuthService.login(role, uname, pass);
                if (u != null) {
                    u.showDashboard(sc);
                } else {
                    System.out.println("❌ Invalid credentials or role mismatch!");
                }
            } else if (op.equals("2")) {
                System.out.print("Role (Employee/Manager/HR): ");
                String role = sc.nextLine().trim();
                System.out.print("Full Name: ");
                String name = sc.nextLine().trim();
                System.out.print("Username: ");
                String uname = sc.nextLine().trim();
                System.out.print("Password: ");
                String pass = sc.nextLine().trim();
                User u = AuthService.signUp(role, uname, name, pass);
                if (u != null) {
                    System.out.println("✅ Registration successful! Please login.");
                }
            }
        }
    }
}
