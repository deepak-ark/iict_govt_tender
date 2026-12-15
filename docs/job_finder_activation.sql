-- ============================================================================================================
-- AI Job Finder (TPO workflow) - database changes
-- Run once on the iict_resume database (MariaDB 10.4+ / XAMPP). Safe to re-run: every statement is idempotent.
--   mysql -u root iict_resume < docs/job_finder_activation.sql
-- ============================================================================================================

-- ---------------------------------------------------------------- 1. new columns on existing tables
ALTER TABLE jobs      ADD COLUMN IF NOT EXISTS job_target        VARCHAR(150) NULL;         -- programme job target an opening was found for

ALTER TABLE companies ADD COLUMN IF NOT EXISTS contact_email     VARCHAR(200) NULL;         -- recruiter / HR e-mail (saved by the TPO)
ALTER TABLE companies ADD COLUMN IF NOT EXISTS contact_name      VARCHAR(150) NULL;
ALTER TABLE companies ADD COLUMN IF NOT EXISTS contact_phone     VARCHAR(40)  NULL;
ALTER TABLE companies ADD COLUMN IF NOT EXISTS enrichment        MEDIUMTEXT   NULL;         -- contacts found automatically on the employer's website (JSON)
ALTER TABLE companies ADD COLUMN IF NOT EXISTS enrichment_status VARCHAR(20)  NULL;         -- found | none | failed
ALTER TABLE companies ADD COLUMN IF NOT EXISTS enriched_at       VARCHAR(40)  NULL;

-- AI-suggested openings already stored keep their role as the job target
UPDATE jobs SET job_target = suggested_role WHERE job_target IS NULL AND suggested_role IS NOT NULL;

-- ---------------------------------------------------------------- 2. new tables
CREATE TABLE IF NOT EXISTS job_finder_runs (
  id int(11) NOT NULL AUTO_INCREMENT,
  program_id int(11) NOT NULL,
  `trigger` varchar(20) NOT NULL,                 -- scheduled | manual
  status varchar(20) NOT NULL,                    -- running | success | partial | failed
  started_at varchar(40) NOT NULL,
  finished_at varchar(40) DEFAULT NULL,
  providers varchar(200) DEFAULT NULL,
  targets_searched int(11) NOT NULL,
  jobs_new int(11) NOT NULL,
  jobs_updated int(11) NOT NULL,
  error_message text DEFAULT NULL,
  created_at datetime NOT NULL DEFAULT current_timestamp(),
  updated_at datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (id),
  KEY program_id (program_id),
  CONSTRAINT job_finder_runs_ibfk_1 FOREIGN KEY (program_id) REFERENCES programs (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS job_employers (        -- employers captured for an AI-suggested opening
  id int(11) NOT NULL AUTO_INCREMENT,
  job_id int(11) NOT NULL,
  company_id int(11) NOT NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_job_employer (job_id, company_id),
  KEY company_id (company_id),
  CONSTRAINT job_employers_ibfk_1 FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE,
  CONSTRAINT job_employers_ibfk_2 FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS placement_submissions (  -- a TPO sharing students' resumes against one job + job target
  id int(11) NOT NULL AUTO_INCREMENT,
  job_id int(11) NOT NULL,
  program_id int(11) NOT NULL,
  job_target varchar(150) NOT NULL,
  channel enum('EMAIL','PORTAL','MANUAL') NOT NULL,
  employer_email varchar(200) DEFAULT NULL,
  subject varchar(250) DEFAULT NULL,
  message text DEFAULT NULL,
  submitted_by_user_id int(11) NOT NULL,
  submitted_at varchar(40) NOT NULL,
  email_status varchar(20) NOT NULL,              -- sent | failed | not_applicable
  created_at datetime NOT NULL DEFAULT current_timestamp(),
  updated_at datetime NOT NULL DEFAULT current_timestamp(),
  employer_company_id int(11) DEFAULT NULL,
  employer_name varchar(200) DEFAULT NULL,
  employer_domain varchar(200) DEFAULT NULL,
  employer_phone varchar(40) DEFAULT NULL,
  employer_contact_name varchar(150) DEFAULT NULL,
  employer_website varchar(300) DEFAULT NULL,
  employer_contact_email varchar(200) DEFAULT NULL,
  email_error varchar(300) DEFAULT NULL,
  PRIMARY KEY (id),
  KEY job_id (job_id),
  KEY program_id (program_id),
  KEY submitted_by_user_id (submitted_by_user_id),
  CONSTRAINT placement_submissions_ibfk_1 FOREIGN KEY (job_id) REFERENCES jobs (id) ON DELETE CASCADE,
  CONSTRAINT placement_submissions_ibfk_2 FOREIGN KEY (program_id) REFERENCES programs (id),
  CONSTRAINT placement_submissions_ibfk_3 FOREIGN KEY (submitted_by_user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS placement_submission_students (  -- one student inside a submission: status + employer response
  id int(11) NOT NULL AUTO_INCREMENT,
  submission_id int(11) NOT NULL,
  student_id int(11) NOT NULL,
  generated_resume_id int(11) DEFAULT NULL,
  match_score float DEFAULT NULL,
  status enum('RECOMMENDED','VIEWED','APPLIED','SHORTLISTED','INTERVIEW','SELECTED','REJECTED','WITHDRAWN') NOT NULL,
  employer_response text DEFAULT NULL,
  responded_at varchar(40) DEFAULT NULL,
  created_at datetime NOT NULL DEFAULT current_timestamp(),
  updated_at datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (id),
  UNIQUE KEY uq_submission_student (submission_id, student_id),
  KEY student_id (student_id),
  KEY generated_resume_id (generated_resume_id),
  CONSTRAINT placement_submission_students_ibfk_1 FOREIGN KEY (submission_id) REFERENCES placement_submissions (id) ON DELETE CASCADE,
  CONSTRAINT placement_submission_students_ibfk_2 FOREIGN KEY (student_id) REFERENCES student_profiles (id) ON DELETE CASCADE,
  CONSTRAINT placement_submission_students_ibfk_3 FOREIGN KEY (generated_resume_id) REFERENCES generated_resumes (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- once per opening: a student's resume can be shared only once for a given job (other jobs stay unrestricted)
ALTER TABLE placement_submission_students ADD COLUMN IF NOT EXISTS job_id int(11) NULL;
UPDATE placement_submission_students ps JOIN placement_submissions s ON s.id = ps.submission_id SET ps.job_id = s.job_id WHERE ps.job_id IS NULL;
ALTER TABLE placement_submission_students MODIFY job_id int(11) NOT NULL;
ALTER TABLE placement_submission_students ADD CONSTRAINT placement_submission_students_job_fk FOREIGN KEY IF NOT EXISTS (job_id) REFERENCES jobs (id) ON DELETE CASCADE;
ALTER TABLE placement_submission_students ADD UNIQUE KEY IF NOT EXISTS uq_job_student (job_id, student_id);

-- ---------------------------------------------------------------- 3. the menu in the TPO (and Admin) login
INSERT INTO menus (code, label, route_path, sort_order)
SELECT 'ai_job_finder', 'AI Job Finder', '/job-finder', 11
WHERE NOT EXISTS (SELECT 1 FROM menus WHERE code = 'ai_job_finder');

INSERT INTO role_menus (role_id, menu_id)
SELECT r.id, m.id FROM roles r JOIN menus m ON m.code = 'ai_job_finder'
WHERE r.code IN ('tpa', 'admin')
  AND NOT EXISTS (SELECT 1 FROM role_menus rm WHERE rm.role_id = r.id AND rm.menu_id = m.id);

-- permissions the screen's API checks (only grants what a role is missing)
INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id FROM roles r JOIN permissions p
WHERE r.code IN ('tpa', 'admin')
  AND p.code IN ('placement.view', 'placement.manage', 'job.view', 'program.view', 'student.view', 'batch.view')
  AND NOT EXISTS (SELECT 1 FROM role_permissions rp WHERE rp.role_id = r.id AND rp.permission_id = p.id);

-- ---------------------------------------------------------------- check
SELECT m.code, m.label, m.route_path, GROUP_CONCAT(r.code) AS roles
FROM menus m LEFT JOIN role_menus rm ON rm.menu_id = m.id LEFT JOIN roles r ON r.id = rm.role_id
WHERE m.code = 'ai_job_finder' GROUP BY m.id;
