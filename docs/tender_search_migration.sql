-- AI Tender page: tender search runs, their listings, and the e-mail recipients (To / CC).
-- Same schema as app/models/tender.py and `python -m app.scripts.migrate_tender_search`.
-- Safe to run on a database that has none of these tables. If they already exist, see PART B.

-- =====================================================================  PART A: fresh install
CREATE TABLE IF NOT EXISTS `tender_search_runs` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `keyword` VARCHAR(120) NOT NULL,
  `triggered_by_user_id` INT NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'running',
  `stage` VARCHAR(20) NOT NULL DEFAULT 'claude',
  `source_status` TEXT NULL,
  `total_found` INT NOT NULL DEFAULT 0,
  `duplicates_removed` INT NOT NULL DEFAULT 0,
  `high_count` INT NOT NULL DEFAULT 0,
  `medium_count` INT NOT NULL DEFAULT 0,
  `low_count` INT NOT NULL DEFAULT 0,
  `email_status` VARCHAR(20) NOT NULL DEFAULT 'pending',
  `email_sent_count` INT NOT NULL DEFAULT 0,
  `email_error` TEXT NULL,
  `error_message` TEXT NULL,
  `started_at` VARCHAR(40) NOT NULL,
  `finished_at` VARCHAR(40) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_tender_search_runs_keyword` (`keyword`),
  KEY `tender_search_runs_user_fk` (`triggered_by_user_id`),
  CONSTRAINT `tender_search_runs_user_fk` FOREIGN KEY (`triggered_by_user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `tender_search_results` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `run_id` INT NOT NULL,
  `rank` INT NOT NULL DEFAULT 0,
  `potential` VARCHAR(10) NOT NULL,
  `potential_reason` VARCHAR(500) NULL,
  `title` VARCHAR(300) NOT NULL,
  `url` VARCHAR(1000) NOT NULL,
  `snippet` TEXT NULL,
  `source` VARCHAR(255) NULL,
  `found_by` VARCHAR(60) NOT NULL,
  `organization` VARCHAR(300) NULL,
  `location` VARCHAR(255) NULL,
  `published_at` VARCHAR(40) NULL,
  `closing_date` VARCHAR(20) NULL,
  `value` VARCHAR(120) NULL,
  `reference_no` VARCHAR(120) NULL,
  `status` VARCHAR(20) NOT NULL DEFAULT 'unknown',
  `kind` VARCHAR(10) NOT NULL DEFAULT 'web',
  `tender_site` TINYINT(1) NOT NULL DEFAULT 0,
  `education_match` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_tender_search_results_run_id` (`run_id`),
  KEY `ix_tender_search_results_potential` (`potential`),
  CONSTRAINT `tender_search_results_run_fk` FOREIGN KEY (`run_id`) REFERENCES `tender_search_runs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `tender_email_recipients` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `email` VARCHAR(190) NOT NULL,
  `name` VARCHAR(120) NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `send_as` VARCHAR(2) NOT NULL DEFAULT 'to',  -- 'to' or 'cc'
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_tender_email_recipients_email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Recipients (edit the addresses; 'to' = To, 'cc' = Cc). Re-running skips addresses already present.
-- INSERT IGNORE INTO `tender_email_recipients` (`email`, `name`, `is_active`, `send_as`) VALUES
--   ('sales@example.com', 'Sales Team', 1, 'to'),
--   ('manager@example.com', 'Manager', 1, 'cc');


-- =====================================================================  PART B: tables already exist
-- Only if tender_email_recipients was created before the To / CC change (it has no `send_as` column).
-- Check first:  SHOW COLUMNS FROM `tender_email_recipients` LIKE 'send_as';
-- ALTER TABLE `tender_email_recipients` ADD COLUMN `send_as` VARCHAR(2) NOT NULL DEFAULT 'to' AFTER `is_active`;

-- Only if the tables were created as MyISAM (check: SHOW TABLE STATUS WHERE Name LIKE 'tender_%';):
-- ALTER TABLE `tender_search_runs` ENGINE=InnoDB;
-- ALTER TABLE `tender_search_results` ENGINE=InnoDB;
-- ALTER TABLE `tender_email_recipients` ENGINE=InnoDB;
