-- ============================================================================
-- SkillTrack-Z: AI-Driven Corporate Training Companion
-- PostgreSQL Database Schema (100% Aligned with Section 4.6 ER Diagram)
-- Course: SE331 Software Engineering Design Capstone Project (DIU)
-- Group-03: Hasanul Islam Sohan (232-35-583), Tanvir Hossain (232-35-118), Shumaiya Shemu (232-35-695)
-- ============================================================================

CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    username VARCHAR(80) UNIQUE NOT NULL,
    password VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('Employee', 'Manager', 'HR')),
    department VARCHAR(80) DEFAULT 'Software Engineering',
    progress_percent INT DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100),
    marks INT DEFAULT 0,
    milestone_stage VARCHAR(30) DEFAULT 'Beginner' CHECK (milestone_stage IN ('Beginner', 'Intermediate', 'Advanced')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE modules (
    module_id VARCHAR(20) PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(80) NOT NULL,
    level VARCHAR(30) NOT NULL CHECK (level IN ('Beginner', 'Intermediate', 'Advanced')),
    content TEXT NOT NULL,
    deadline DATE,
    is_hidden_bonus BOOLEAN DEFAULT FALSE,
    created_by INT REFERENCES users(user_id) ON DELETE SET NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE enrollments (
    enrollment_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    module_id VARCHAR(20) NOT NULL REFERENCES modules(module_id) ON DELETE CASCADE,
    assigned_by INT REFERENCES users(user_id) ON DELETE SET NULL,
    progress INT DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    quiz_score INT DEFAULT 0,
    status VARCHAR(30) DEFAULT 'Assigned' CHECK (status IN ('Assigned', 'In Progress', 'Completed', 'Overdue')),
    deadline DATE,
    enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    UNIQUE(user_id, module_id)
);

CREATE TABLE quizzes (
    quiz_id VARCHAR(20) PRIMARY KEY,
    module_id VARCHAR(20) UNIQUE NOT NULL REFERENCES modules(module_id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    questions JSONB NOT NULL,
    total_questions INT NOT NULL DEFAULT 5,
    deadline DATE
);

CREATE TABLE tasks (
    task_id VARCHAR(20) PRIMARY KEY,
    module_id VARCHAR(20) REFERENCES modules(module_id) ON DELETE CASCADE,
    assigned_by INT REFERENCES users(user_id) ON DELETE SET NULL,
    assigned_to INT REFERENCES users(user_id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    status VARCHAR(30) DEFAULT 'Pending' CHECK (status IN ('Pending', 'In Progress', 'Completed', 'Overdue')),
    deadline DATE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE badges (
    badge_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    title VARCHAR(100) NOT NULL,
    icon VARCHAR(30) DEFAULT '🏅',
    awarded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE recommendations (
    recommendation_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    module_id VARCHAR(20) NOT NULL REFERENCES modules(module_id) ON DELETE CASCADE,
    score NUMERIC(5,2) NOT NULL,
    reason TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE certificates (
    certificate_id VARCHAR(30) PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    module_id VARCHAR(20) NOT NULL REFERENCES modules(module_id) ON DELETE CASCADE,
    issued_by INT REFERENCES users(user_id) ON DELETE SET NULL,
    verification_status VARCHAR(30) DEFAULT 'Pending HR Review' CHECK (verification_status IN ('Pending HR Review', 'Approved', 'Rejected')),
    issued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE feedbacks (
    feedback_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    module_id VARCHAR(20) NOT NULL REFERENCES modules(module_id) ON DELETE CASCADE,
    rating INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE notifications (
    notification_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    related_module_id VARCHAR(20) REFERENCES modules(module_id) ON DELETE SET NULL,
    related_task_id VARCHAR(20) REFERENCES tasks(task_id) ON DELETE SET NULL,
    type VARCHAR(40) NOT NULL CHECK (type IN ('Assignment', 'Due', 'Overdue Alert', 'Recommendation', 'Badge', 'Certificate', 'Message', 'System')),
    message TEXT NOT NULL,
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Seed Data for Group-03 Team Members
INSERT INTO users (name, email, username, password, role, department, progress_percent, marks, milestone_stage) VALUES
('Hasanul Islam Sohan', 'sohan232-35-583@diu.edu.bd', 'sohan', 'hashed_1234', 'Employee', 'AI & Backend Engineering', 72, 340, 'Intermediate'),
('Tanvir Hossain', 'tanvir232-35-118@diu.edu.bd', 'tanvir', 'hashed_1234', 'Manager', 'Engineering Management', 100, 500, 'Advanced'),
('Shumaiya Shemu', 'shumaiya232-35-695@diu.edu.bd', 'shumaiya', 'hashed_1234', 'HR', 'Human Resources & L&D', 100, 450, 'Advanced');

INSERT INTO modules (module_id, title, category, level, content, deadline, is_hidden_bonus, created_by) VALUES
('M101', 'Spring Boot & Microservices Architecture', 'Backend Engineering', 'Intermediate', 'Build resilient microservices with Spring Boot 3, Spring Security, JPA, and RESTful API gateways.', '2026-11-28', FALSE, 3),
('M102', 'Applied AI & RAG Pipelines in Python', 'Artificial Intelligence', 'Advanced', 'Design enterprise Retrieval-Augmented Generation (RAG) workflows, embeddings, and adaptive recommendation models.', '2026-12-05', FALSE, 3),
('M103', 'PostgreSQL Indexing & Query Optimization', 'Database Engineering', 'Beginner', 'Master ER modeling, normalization, B-Tree/GIN indexing, and transaction isolation levels.', '2026-11-22', FALSE, 3),
('M104', 'Agile Scrum & Corporate DevOps Culture', 'Software Engineering', 'Beginner', 'Iterative sprint planning, CI/CD automation, code review standards, and stakeholder retrospectives.', '2026-11-25', FALSE, 3),
('M999', 'Executive AI System Design Masterclass (Hidden Bonus)', 'Executive Leadership', 'Advanced', 'Exclusive gamified unlockable module covering multi-region AI architecture and enterprise governance.', '2026-12-31', TRUE, 3);


-- Employee-to-Manager support conversations
CREATE TABLE conversations (
    conversation_id SERIAL PRIMARY KEY,
    employee_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    manager_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    subject VARCHAR(140) NOT NULL,
    category VARCHAR(30) NOT NULL CHECK (category IN ('Training Request', 'Training Issue', 'General Question')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (employee_id <> manager_id)
);

CREATE TABLE direct_messages (
    message_id SERIAL PRIMARY KEY,
    conversation_id INT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    sender_id INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    body TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 4000),
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_conversations_employee_updated ON conversations(employee_id, updated_at DESC);
CREATE INDEX idx_conversations_manager_updated ON conversations(manager_id, updated_at DESC);
CREATE INDEX idx_direct_messages_conversation_created ON direct_messages(conversation_id, created_at);
