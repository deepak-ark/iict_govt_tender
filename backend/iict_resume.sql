-- phpMyAdmin SQL Dump
-- version 5.2.0
-- https://www.phpmyadmin.net/
--
-- Host: 127.0.0.1
-- Generation Time: Sep 13, 2026 at 09:44 PM
-- Server version: 10.4.25-MariaDB
-- PHP Version: 7.4.30

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- Database: `iict_resume`
--

-- --------------------------------------------------------

--
-- Table structure for table `ai_jobs`
--

CREATE TABLE `ai_jobs` (
  `id` int(11) NOT NULL,
  `kind` enum('RESUME_EXTRACTION','PORTFOLIO_GENERATION','JOB_EXTRACTION','JOB_MATCHING') NOT NULL,
  `status` enum('QUEUED','PROCESSING','SUCCEEDED','FAILED') NOT NULL,
  `provider` varchar(40) NOT NULL,
  `model` varchar(80) NOT NULL,
  `input_ref` varchar(255) DEFAULT NULL,
  `output_ref` varchar(255) DEFAULT NULL,
  `celery_task_id` varchar(80) DEFAULT NULL,
  `error_message` text DEFAULT NULL,
  `duration_ms` int(11) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `ai_provider_configs`
--

CREATE TABLE `ai_provider_configs` (
  `id` int(11) NOT NULL,
  `provider_code` varchar(40) NOT NULL,
  `model` varchar(80) NOT NULL,
  `api_base` varchar(255) DEFAULT NULL,
  `temperature` float NOT NULL,
  `max_tokens` int(11) NOT NULL,
  `timeout_seconds` int(11) NOT NULL,
  `is_active` int(11) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `approval_history`
--

CREATE TABLE `approval_history` (
  `id` int(11) NOT NULL,
  `approval_request_id` int(11) NOT NULL,
  `actor_id` int(11) NOT NULL,
  `from_status` varchar(30) DEFAULT NULL,
  `to_status` varchar(30) NOT NULL,
  `comments` text DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `approval_requests`
--

CREATE TABLE `approval_requests` (
  `id` int(11) NOT NULL,
  `entity_type` enum('STUDENT_PROFILE','PROJECT','CERTIFICATION','PORTFOLIO','PLACEMENT_PROFILE') NOT NULL,
  `entity_id` int(11) NOT NULL,
  `submitted_by` int(11) NOT NULL,
  `reviewer_id` int(11) DEFAULT NULL,
  `status` enum('SUBMITTED','UNDER_REVIEW','CHANGES_REQUESTED','APPROVED','REJECTED') NOT NULL,
  `comments` text DEFAULT NULL,
  `submitted_at` varchar(40) NOT NULL,
  `reviewed_at` varchar(40) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `audit_logs`
--

CREATE TABLE `audit_logs` (
  `id` int(11) NOT NULL,
  `actor_user_id` int(11) DEFAULT NULL,
  `action` varchar(80) NOT NULL,
  `entity_type` varchar(60) DEFAULT NULL,
  `entity_id` int(11) DEFAULT NULL,
  `metadata_json` text DEFAULT NULL,
  `ip_address` varchar(64) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `batches`
--

CREATE TABLE `batches` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `name` varchar(150) NOT NULL,
  `code` varchar(60) NOT NULL,
  `year` int(11) NOT NULL,
  `capacity` int(11) DEFAULT NULL,
  `start_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `status` enum('ACTIVE','INACTIVE','ARCHIVED') NOT NULL,
  `current_teacher_id` int(11) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `batches`
--

INSERT INTO `batches` (`id`, `program_id`, `name`, `code`, `year`, `capacity`, `start_date`, `end_date`, `status`, `current_teacher_id`, `created_at`, `updated_at`) VALUES
(1, 1, 'Game Dev Batch 1 (2026)', 'IICT-GAME-2026-01', 2026, 40, NULL, NULL, 'ACTIVE', 2, '2026-09-14 00:54:30', '2026-09-14 00:56:19'),
(2, 1, 'Game Dev Batch 2 (2026)', 'IICT-GAME-2026-02', 2026, 35, NULL, NULL, 'ACTIVE', 2, '2026-09-14 00:56:19', '2026-09-14 00:56:19'),
(3, 1, 'Game Dev Batch 3 (2027)', 'IICT-GAME-2027-03', 2027, 30, NULL, NULL, 'ACTIVE', 1, '2026-09-14 00:56:19', '2026-09-14 00:56:19'),
(4, 1, 'Test', 'test-94234', 2026, NULL, NULL, NULL, 'ACTIVE', NULL, '2026-09-14 00:56:19', '2026-09-14 00:56:19'),
(5, 2, 'CERTIFCATE 1', ' Batch Code', 2026, NULL, NULL, NULL, 'ACTIVE', 2, '2026-09-14 00:56:19', '2026-09-14 00:56:19'),
(6, 2, 'CERTIFICATE 2', 'CERTIFICATE 2', 2026, NULL, NULL, NULL, 'ACTIVE', 1, '2026-09-14 00:56:19', '2026-09-14 00:56:19');

-- --------------------------------------------------------

--
-- Table structure for table `batch_assignment_logs`
--

CREATE TABLE `batch_assignment_logs` (
  `id` int(11) NOT NULL,
  `batch_id` int(11) NOT NULL,
  `teacher_id` int(11) DEFAULT NULL,
  `previous_teacher_id` int(11) DEFAULT NULL,
  `action` enum('ASSIGNED','REASSIGNED','UNASSIGNED') NOT NULL,
  `performed_by_user_id` int(11) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `batch_assignment_logs`
--

INSERT INTO `batch_assignment_logs` (`id`, `batch_id`, `teacher_id`, `previous_teacher_id`, `action`, `performed_by_user_id`, `created_at`, `updated_at`) VALUES
(1, 1, 1, NULL, 'ASSIGNED', 1, '2026-09-14 00:54:32', '2026-09-14 00:54:32');

-- --------------------------------------------------------

--
-- Table structure for table `certifications`
--

CREATE TABLE `certifications` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `name` varchar(200) NOT NULL,
  `issuing_organization` varchar(200) DEFAULT NULL,
  `credential_id` varchar(120) DEFAULT NULL,
  `issue_date` date DEFAULT NULL,
  `expiry_date` date DEFAULT NULL,
  `credential_url` varchar(300) DEFAULT NULL,
  `proof_asset_id` int(11) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `companies`
--

CREATE TABLE `companies` (
  `id` int(11) NOT NULL,
  `name` varchar(200) NOT NULL,
  `website` varchar(300) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `configurations`
--

CREATE TABLE `configurations` (
  `id` int(11) NOT NULL,
  `key` varchar(100) NOT NULL,
  `value` varchar(500) NOT NULL,
  `description` varchar(255) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `configurations`
--

INSERT INTO `configurations` (`id`, `key`, `value`, `description`, `created_at`, `updated_at`) VALUES
(1, 'job_extraction.default_cron', '0 7 * * *', 'Default daily job-extraction time (24h, server timezone). Overridable via PUT /scheduler/config or per-source.', '2026-09-14 00:54:30', '2026-09-14 00:54:30');

-- --------------------------------------------------------

--
-- Table structure for table `extraction_runs`
--

CREATE TABLE `extraction_runs` (
  `id` int(11) NOT NULL,
  `job_source_id` int(11) NOT NULL,
  `trigger` enum('SCHEDULED','MANUAL','RETRY') NOT NULL,
  `status` enum('SUCCESS','PARTIAL','FAILED','RUNNING') NOT NULL,
  `started_at` varchar(40) NOT NULL,
  `finished_at` varchar(40) DEFAULT NULL,
  `jobs_extracted` int(11) NOT NULL,
  `jobs_new` int(11) NOT NULL,
  `jobs_updated` int(11) NOT NULL,
  `jobs_failed` int(11) NOT NULL,
  `error_message` text DEFAULT NULL,
  `celery_task_id` varchar(80) DEFAULT NULL,
  `retry_count` int(11) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `file_assets`
--

CREATE TABLE `file_assets` (
  `id` int(11) NOT NULL,
  `owner_user_id` int(11) DEFAULT NULL,
  `filename` varchar(255) NOT NULL,
  `content_type` varchar(120) NOT NULL,
  `size_bytes` bigint(20) NOT NULL,
  `storage_path` varchar(500) NOT NULL,
  `checksum_sha256` varchar(64) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `jobs`
--

CREATE TABLE `jobs` (
  `id` int(11) NOT NULL,
  `company_id` int(11) DEFAULT NULL,
  `job_source_id` int(11) DEFAULT NULL,
  `program_id` int(11) DEFAULT NULL,
  `external_id_hash` varchar(64) NOT NULL,
  `job_title` varchar(200) NOT NULL,
  `description` text DEFAULT NULL,
  `location` varchar(150) DEFAULT NULL,
  `work_mode` varchar(40) DEFAULT NULL,
  `employment_type` enum('FULL_TIME','INTERNSHIP','CONTRACT') DEFAULT NULL,
  `experience_required` varchar(80) DEFAULT NULL,
  `salary_min` float DEFAULT NULL,
  `salary_max` float DEFAULT NULL,
  `application_url` varchar(500) NOT NULL,
  `source` varchar(40) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `last_seen_at` varchar(40) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `job_match_results`
--

CREATE TABLE `job_match_results` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `job_id` int(11) NOT NULL,
  `skill_match_score` float NOT NULL,
  `semantic_score` float DEFAULT NULL,
  `final_score` float NOT NULL,
  `explanation_json` text DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `job_skills`
--

CREATE TABLE `job_skills` (
  `id` int(11) NOT NULL,
  `job_id` int(11) NOT NULL,
  `skill_id` int(11) DEFAULT NULL,
  `skill_name_raw` varchar(120) NOT NULL,
  `is_required` tinyint(1) NOT NULL,
  `importance` float NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `job_sources`
--

CREATE TABLE `job_sources` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `label` varchar(150) NOT NULL,
  `url` varchar(500) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `cron_override` varchar(60) DEFAULT NULL,
  `last_run_at` varchar(40) DEFAULT NULL,
  `consecutive_failure_count` int(11) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `job_sources`
--

INSERT INTO `job_sources` (`id`, `program_id`, `label`, `url`, `is_active`, `cron_override`, `last_run_at`, `consecutive_failure_count`, `created_at`, `updated_at`) VALUES
(1, 1, 'Sample: Lakshya Digital careers', 'https://www.linkedin.com/company/lakshya-digital/jobs/', 1, NULL, NULL, 0, '2026-09-14 00:54:30', '2026-09-14 00:54:30');

-- --------------------------------------------------------

--
-- Table structure for table `link_verification_results`
--

CREATE TABLE `link_verification_results` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `link_type` varchar(30) NOT NULL,
  `url` varchar(500) NOT NULL,
  `is_reachable` tinyint(1) DEFAULT NULL,
  `has_correct_permissions` tinyint(1) DEFAULT NULL,
  `http_status` int(11) DEFAULT NULL,
  `error_message` varchar(300) DEFAULT NULL,
  `checked_at` varchar(40) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `notifications`
--

CREATE TABLE `notifications` (
  `id` int(11) NOT NULL,
  `user_id` int(11) NOT NULL,
  `type` enum('APPROVAL_DECISION','RESUME_EXTRACTION_READY','JOB_EXTRACTION_FAILED','SYSTEM') NOT NULL,
  `title` varchar(200) NOT NULL,
  `body` text DEFAULT NULL,
  `is_read` tinyint(1) NOT NULL,
  `related_entity_type` varchar(40) DEFAULT NULL,
  `related_entity_id` int(11) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `permissions`
--

CREATE TABLE `permissions` (
  `id` int(11) NOT NULL,
  `code` varchar(80) NOT NULL,
  `description` varchar(255) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `permissions`
--

INSERT INTO `permissions` (`id`, `code`, `description`, `created_at`, `updated_at`) VALUES
(1, 'program.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(2, 'program.create', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(3, 'program.update', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(4, 'program.delete', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(5, 'program.publish', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(6, 'skill.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(7, 'skill.create', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(8, 'skill.update', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(9, 'skill.delete', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(10, 'batch.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(11, 'batch.create', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(12, 'batch.update', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(13, 'batch.reassign', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(14, 'student.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(15, 'student.update', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(16, 'student.approve', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(17, 'student.reject', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(18, 'teacher.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(19, 'teacher.assign', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(20, 'placement.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(21, 'placement.manage', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(22, 'placement.approve', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(23, 'job.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(24, 'job.create', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(25, 'job.update', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(26, 'portfolio.generate', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(27, 'portfolio.approve', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(28, 'portfolio.download', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(29, 'reports.view', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(30, 'reports.export', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30');

-- --------------------------------------------------------

--
-- Table structure for table `placement_preferences`
--

CREATE TABLE `placement_preferences` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `role_priority_1` varchar(150) DEFAULT NULL,
  `role_priority_2` varchar(150) DEFAULT NULL,
  `role_priority_3` varchar(150) DEFAULT NULL,
  `preferred_locations` varchar(255) DEFAULT NULL,
  `work_mode` varchar(40) DEFAULT NULL,
  `employment_type` varchar(40) DEFAULT NULL,
  `expected_salary` varchar(60) DEFAULT NULL,
  `willing_to_relocate` tinyint(1) NOT NULL,
  `notice_period` varchar(60) DEFAULT NULL,
  `open_to_internship` tinyint(1) NOT NULL,
  `open_to_full_time` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `portfolio_generations`
--

CREATE TABLE `portfolio_generations` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `template_code` varchar(40) NOT NULL,
  `content_json` text DEFAULT NULL,
  `status` enum('NOT_GENERATED','GENERATING','GENERATED','UNDER_REVIEW','CHANGES_REQUIRED','APPROVED','PUBLISHED') NOT NULL,
  `published_url` varchar(300) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `professional_profiles`
--

CREATE TABLE `professional_profiles` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `employment_status` varchar(60) DEFAULT NULL,
  `experience_level` varchar(60) DEFAULT NULL,
  `total_experience_years` float DEFAULT NULL,
  `current_organization` varchar(150) DEFAULT NULL,
  `current_designation` varchar(150) DEFAULT NULL,
  `career_summary` varchar(600) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `programs`
--

CREATE TABLE `programs` (
  `id` int(11) NOT NULL,
  `name` varchar(200) NOT NULL,
  `code` varchar(40) NOT NULL,
  `duration_label` varchar(60) DEFAULT NULL,
  `status` enum('DRAFT','PUBLISHED','UNPUBLISHED','ARCHIVED') NOT NULL,
  `tagline` varchar(200) DEFAULT NULL,
  `short_description` varchar(300) DEFAULT NULL,
  `description` text DEFAULT NULL,
  `cover_image_asset_id` int(11) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `programs`
--

INSERT INTO `programs` (`id`, `name`, `code`, `duration_label`, `status`, `tagline`, `short_description`, `description`, `cover_image_asset_id`, `created_at`, `updated_at`) VALUES
(1, 'UG Diploma in Interactive Video Game Design & Development', 'UG-GAME-DEV', '2 yrs', 'PUBLISHED', NULL, NULL, 'Seeded to mirror the iict-student.zip prototype\'s sample data.', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(2, 'Certificate in E-Sports & Gaming Management', 'CERT-ESPORTS', '6 months', 'PUBLISHED', NULL, NULL, 'Seeded to restore demo parity after DB recovery.', NULL, '2026-09-14 00:56:19', '2026-09-14 00:56:19');

-- --------------------------------------------------------

--
-- Table structure for table `program_careers`
--

CREATE TABLE `program_careers` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `role_title` varchar(150) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `program_careers`
--

INSERT INTO `program_careers` (`id`, `program_id`, `role_title`, `sort_order`) VALUES
(1, 1, 'Game Designer', 0),
(2, 1, 'Gameplay Programmer', 1),
(3, 1, 'Level Designer', 2),
(4, 1, 'Unity Developer', 3),
(5, 1, 'Unreal Developer', 4),
(6, 1, 'Game QA Tester', 5);

-- --------------------------------------------------------

--
-- Table structure for table `program_declaration_lines`
--

CREATE TABLE `program_declaration_lines` (
  `id` int(11) NOT NULL,
  `program_id` int(11) DEFAULT NULL,
  `text` varchar(500) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `program_declaration_lines`
--

INSERT INTO `program_declaration_lines` (`id`, `program_id`, `text`, `sort_order`) VALUES
(1, 1, 'I confirm that all information provided is accurate.', 0),
(2, 1, 'I confirm portfolio and project links are functional and represent my own work.', 1),
(3, 1, 'I consent to IICT sharing my resume with prospective employers for placement.', 2);

-- --------------------------------------------------------

--
-- Table structure for table `program_enrollment_steps`
--

CREATE TABLE `program_enrollment_steps` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `text` varchar(400) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `program_features`
--

CREATE TABLE `program_features` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `text` varchar(400) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `program_objectives`
--

CREATE TABLE `program_objectives` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `text` varchar(400) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `program_opportunity_categories`
--

CREATE TABLE `program_opportunity_categories` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `name` varchar(150) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `program_opportunity_roles`
--

CREATE TABLE `program_opportunity_roles` (
  `id` int(11) NOT NULL,
  `category_id` int(11) NOT NULL,
  `text` varchar(400) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `program_projects`
--

CREATE TABLE `program_projects` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `title` varchar(200) NOT NULL,
  `default_tools` varchar(255) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `program_projects`
--

INSERT INTO `program_projects` (`id`, `program_id`, `title`, `default_tools`, `is_active`, `created_at`, `updated_at`) VALUES
(1, 1, 'Data Acquisition and Display System (Industry Project)', 'Arduino, Inductive Sensor', 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(2, 1, 'Virtual Wardrobe (Industry Project)', 'Python, Flask, HTML/CSS', 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30');

-- --------------------------------------------------------

--
-- Table structure for table `program_required_links`
--

CREATE TABLE `program_required_links` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `link_type` enum('LINKEDIN','PORTFOLIO','GITHUB','YOUTUBE','ARTSTATION','BEHANCE') NOT NULL,
  `is_required` tinyint(1) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `program_required_links`
--

INSERT INTO `program_required_links` (`id`, `program_id`, `link_type`, `is_required`) VALUES
(1, 1, 'LINKEDIN', 1),
(2, 1, 'PORTFOLIO', 1),
(3, 1, 'GITHUB', 1);

-- --------------------------------------------------------

--
-- Table structure for table `program_skills`
--

CREATE TABLE `program_skills` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `skill_id` int(11) NOT NULL,
  `is_suggested` tinyint(1) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `program_skills`
--

INSERT INTO `program_skills` (`id`, `program_id`, `skill_id`, `is_suggested`) VALUES
(1, 1, 1, 1),
(2, 1, 2, 1),
(3, 1, 3, 1),
(4, 1, 4, 1),
(5, 1, 5, 1),
(6, 1, 6, 1),
(7, 1, 7, 1),
(8, 1, 8, 1);

-- --------------------------------------------------------

--
-- Table structure for table `program_usps`
--

CREATE TABLE `program_usps` (
  `id` int(11) NOT NULL,
  `program_id` int(11) NOT NULL,
  `text` varchar(400) NOT NULL,
  `sort_order` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `project_skills`
--

CREATE TABLE `project_skills` (
  `id` int(11) NOT NULL,
  `project_id` int(11) NOT NULL,
  `skill_id` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `resumes`
--

CREATE TABLE `resumes` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `file_asset_id` int(11) NOT NULL,
  `original_filename` varchar(255) NOT NULL,
  `template_code` varchar(40) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `resume_extractions`
--

CREATE TABLE `resume_extractions` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `resume_id` int(11) NOT NULL,
  `ai_job_id` int(11) DEFAULT NULL,
  `extracted_json` text NOT NULL,
  `diff_json` text DEFAULT NULL,
  `status` enum('PENDING_REVIEW','PARTIALLY_ACCEPTED','ACCEPTED','REJECTED') NOT NULL,
  `reviewed_at` varchar(40) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `roles`
--

CREATE TABLE `roles` (
  `id` int(11) NOT NULL,
  `code` varchar(40) NOT NULL,
  `name` varchar(80) NOT NULL,
  `description` varchar(255) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `roles`
--

INSERT INTO `roles` (`id`, `code`, `name`, `description`, `created_at`, `updated_at`) VALUES
(1, 'student', 'Student', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(2, 'teacher', 'Teacher', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(3, 'admin', 'Admin', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(4, 'tpa', 'TPA', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(5, 'super_admin', 'Super Admin', NULL, '2026-09-14 00:54:30', '2026-09-14 00:54:30');

-- --------------------------------------------------------

--
-- Table structure for table `role_permissions`
--

CREATE TABLE `role_permissions` (
  `id` int(11) NOT NULL,
  `role_id` int(11) NOT NULL,
  `permission_id` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `role_permissions`
--

INSERT INTO `role_permissions` (`id`, `role_id`, `permission_id`) VALUES
(79, 1, 1),
(80, 1, 6),
(81, 1, 23),
(72, 2, 1),
(73, 2, 6),
(74, 2, 10),
(75, 2, 14),
(76, 2, 16),
(77, 2, 17),
(78, 2, 29),
(31, 3, 1),
(32, 3, 6),
(33, 3, 7),
(34, 3, 8),
(35, 3, 9),
(36, 3, 10),
(37, 3, 11),
(38, 3, 12),
(39, 3, 13),
(40, 3, 14),
(41, 3, 15),
(42, 3, 16),
(43, 3, 17),
(44, 3, 18),
(45, 3, 19),
(46, 3, 20),
(47, 3, 21),
(48, 3, 22),
(49, 3, 23),
(50, 3, 24),
(51, 3, 25),
(52, 3, 26),
(53, 3, 27),
(54, 3, 28),
(55, 3, 29),
(56, 3, 30),
(57, 4, 1),
(58, 4, 6),
(59, 4, 10),
(60, 4, 14),
(61, 4, 20),
(62, 4, 21),
(63, 4, 22),
(64, 4, 23),
(65, 4, 24),
(66, 4, 25),
(67, 4, 26),
(68, 4, 27),
(69, 4, 28),
(70, 4, 29),
(71, 4, 30),
(1, 5, 1),
(2, 5, 2),
(3, 5, 3),
(4, 5, 4),
(5, 5, 5),
(6, 5, 6),
(7, 5, 7),
(8, 5, 8),
(9, 5, 9),
(10, 5, 10),
(11, 5, 11),
(12, 5, 12),
(13, 5, 13),
(14, 5, 14),
(15, 5, 15),
(16, 5, 16),
(17, 5, 17),
(18, 5, 18),
(19, 5, 19),
(20, 5, 20),
(21, 5, 21),
(22, 5, 22),
(23, 5, 23),
(24, 5, 24),
(25, 5, 25),
(26, 5, 26),
(27, 5, 27),
(28, 5, 28),
(29, 5, 29),
(30, 5, 30);

-- --------------------------------------------------------

--
-- Table structure for table `roster_import_batches`
--

CREATE TABLE `roster_import_batches` (
  `id` int(11) NOT NULL,
  `uploaded_by` int(11) NOT NULL,
  `original_filename` varchar(255) NOT NULL,
  `status` enum('PROCESSING','COMPLETED','COMPLETED_WITH_ERRORS','FAILED') NOT NULL,
  `total_rows` int(11) NOT NULL,
  `matched_rows` int(11) NOT NULL,
  `error_rows` int(11) NOT NULL,
  `error_detail_json` text DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `skills`
--

CREATE TABLE `skills` (
  `id` int(11) NOT NULL,
  `name` varchar(120) NOT NULL,
  `code` varchar(120) NOT NULL,
  `category` enum('TECHNICAL','SOFTWARE','CREATIVE','SOFT_SKILL','INDUSTRY','DOMAIN') NOT NULL,
  `description` varchar(255) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `skills`
--

INSERT INTO `skills` (`id`, `name`, `code`, `category`, `description`, `is_active`, `created_at`, `updated_at`) VALUES
(1, 'Unity', 'unity', 'SOFTWARE', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(2, 'Unreal Engine', 'unreal-engine', 'SOFTWARE', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(3, 'C#', 'c#', 'TECHNICAL', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(4, 'C++', 'c++', 'TECHNICAL', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(5, 'Blender', 'blender', 'SOFTWARE', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(6, 'Git', 'git', 'TECHNICAL', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(7, 'Game Design', 'game-design', 'DOMAIN', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30'),
(8, 'Level Design', 'level-design', 'DOMAIN', NULL, 1, '2026-09-14 00:54:30', '2026-09-14 00:54:30');

-- --------------------------------------------------------

--
-- Table structure for table `student_awards`
--

CREATE TABLE `student_awards` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `title` varchar(200) NOT NULL,
  `issuer` varchar(200) DEFAULT NULL,
  `award_date` date DEFAULT NULL,
  `description` varchar(400) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `student_declaration_acceptance`
--

CREATE TABLE `student_declaration_acceptance` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `declaration_line_id` int(11) NOT NULL,
  `accepted` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `student_education`
--

CREATE TABLE `student_education` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `qualification` varchar(120) NOT NULL,
  `stream` varchar(150) DEFAULT NULL,
  `institution` varchar(200) DEFAULT NULL,
  `university_or_board` varchar(200) DEFAULT NULL,
  `completion_month` varchar(7) DEFAULT NULL,
  `grade` varchar(30) DEFAULT NULL,
  `sort_order` int(11) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `student_experience`
--

CREATE TABLE `student_experience` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `title` varchar(150) NOT NULL,
  `organization` varchar(150) NOT NULL,
  `employment_type` varchar(40) DEFAULT NULL,
  `start_month` varchar(7) DEFAULT NULL,
  `end_month` varchar(7) DEFAULT NULL,
  `description` varchar(1000) DEFAULT NULL,
  `sort_order` int(11) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `student_job_applications`
--

CREATE TABLE `student_job_applications` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `job_id` int(11) NOT NULL,
  `status` enum('RECOMMENDED','VIEWED','APPLIED','SHORTLISTED','INTERVIEW','SELECTED','REJECTED','WITHDRAWN') NOT NULL,
  `match_score` float DEFAULT NULL,
  `applied_at` varchar(40) DEFAULT NULL,
  `remarks` varchar(500) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `student_profiles`
--

CREATE TABLE `student_profiles` (
  `id` int(11) NOT NULL,
  `user_id` int(11) NOT NULL,
  `student_code` varchar(40) NOT NULL,
  `program_id` int(11) DEFAULT NULL,
  `batch_id` int(11) DEFAULT NULL,
  `first_name` varchar(80) NOT NULL,
  `last_name` varchar(80) NOT NULL,
  `gender` enum('FEMALE','MALE','NON_BINARY','UNDISCLOSED') DEFAULT NULL,
  `year_of_passing` int(11) DEFAULT NULL,
  `city` varchar(100) DEFAULT NULL,
  `state` varchar(100) DEFAULT NULL,
  `country` varchar(100) DEFAULT NULL,
  `profile_photo_asset_id` int(11) DEFAULT NULL,
  `phone` varchar(20) DEFAULT NULL,
  `professional_email` varchar(190) DEFAULT NULL,
  `linkedin_url` varchar(300) DEFAULT NULL,
  `portfolio_url` varchar(300) DEFAULT NULL,
  `github_url` varchar(300) DEFAULT NULL,
  `youtube_url` varchar(300) DEFAULT NULL,
  `artstation_url` varchar(300) DEFAULT NULL,
  `behance_url` varchar(300) DEFAULT NULL,
  `professional_summary` varchar(600) DEFAULT NULL,
  `approval_status` enum('DRAFT','SUBMITTED','UNDER_REVIEW','CHANGES_REQUESTED','APPROVED') NOT NULL,
  `submitted_at` varchar(40) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `student_profiles`
--

INSERT INTO `student_profiles` (`id`, `user_id`, `student_code`, `program_id`, `batch_id`, `first_name`, `last_name`, `gender`, `year_of_passing`, `city`, `state`, `country`, `profile_photo_asset_id`, `phone`, `professional_email`, `linkedin_url`, `portfolio_url`, `github_url`, `youtube_url`, `artstation_url`, `behance_url`, `professional_summary`, `approval_status`, `submitted_at`, `created_at`, `updated_at`) VALUES
(1, 5, 'IICT2024-DEMO01', 1, 1, 'Tanish', 'Patel', NULL, NULL, 'Mumbai', 'Maharashtra', 'India', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 'DRAFT', NULL, '2026-09-14 00:54:32', '2026-09-14 00:56:38');

-- --------------------------------------------------------

--
-- Table structure for table `student_projects`
--

CREATE TABLE `student_projects` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `program_project_id` int(11) DEFAULT NULL,
  `title_override` varchar(200) DEFAULT NULL,
  `description` varchar(500) DEFAULT NULL,
  `tools` varchar(255) DEFAULT NULL,
  `project_url` varchar(300) DEFAULT NULL,
  `sort_order` int(11) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `student_skills`
--

CREATE TABLE `student_skills` (
  `id` int(11) NOT NULL,
  `student_id` int(11) NOT NULL,
  `skill_id` int(11) DEFAULT NULL,
  `custom_name` varchar(120) DEFAULT NULL,
  `kind` enum('SOFTWARE','PROFESSIONAL_SOFT') NOT NULL,
  `proficiency` enum('BEGINNER','INTERMEDIATE','ADVANCED') NOT NULL,
  `is_primary` tinyint(1) NOT NULL,
  `source` varchar(20) NOT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- --------------------------------------------------------

--
-- Table structure for table `teachers`
--

CREATE TABLE `teachers` (
  `id` int(11) NOT NULL,
  `user_id` int(11) NOT NULL,
  `employee_code` varchar(40) DEFAULT NULL,
  `department` varchar(120) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `teachers`
--

INSERT INTO `teachers` (`id`, `user_id`, `employee_code`, `department`, `created_at`, `updated_at`) VALUES
(1, 4, NULL, 'Game Design', '2026-09-14 00:54:31', '2026-09-14 00:54:31'),
(2, 6, NULL, 'Game Design', '2026-09-14 00:56:19', '2026-09-14 00:56:19');

-- --------------------------------------------------------

--
-- Table structure for table `users`
--

CREATE TABLE `users` (
  `id` int(11) NOT NULL,
  `email` varchar(190) NOT NULL,
  `hashed_password` varchar(255) NOT NULL,
  `full_name` varchar(150) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `is_verified` tinyint(1) NOT NULL,
  `last_login_at` varchar(40) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `users`
--

INSERT INTO `users` (`id`, `email`, `hashed_password`, `full_name`, `is_active`, `is_verified`, `last_login_at`, `created_at`, `updated_at`) VALUES
(1, 'admin@iict.example', '$2b$12$bBVWp9g5wj5n8xZu/.6sYubyHWa0A8gfs7LMF3ZDIu35hZPRnmy5q', 'Platform Super Admin', 1, 1, '2026-09-13T19:25:16.353966+00:00', '2026-09-14 00:54:30', '2026-09-14 00:55:16'),
(2, 'ops@iict.example', '$2b$12$WGWhyRHE2jDntkTLsoKzGuT2VpNJaimxYkBJlUlGR0B9zQhc.1uh2', 'Priya Sharma', 1, 1, NULL, '2026-09-14 00:54:31', '2026-09-14 00:54:31'),
(3, 'tpo@iict.example', '$2b$12$JofBDwU.NUG7lkXyd1e3ROzudZlgfHWo.4ZZD04yJTBVu.ckMgLEC', 'Rahul Verma', 1, 1, NULL, '2026-09-14 00:54:31', '2026-09-14 00:54:31'),
(4, 'faculty@iict.example', '$2b$12$Eoy/wc1MRhv6E9lE6LUDU.TfvB/3by9Bb2DFgtkzbaddqyjb.IxUa', 'Dr. Rajesh Varma', 1, 1, NULL, '2026-09-14 00:54:31', '2026-09-14 00:54:31'),
(5, 'student@iict.example', '$2b$12$/qkpELd/2P8RgD5W2h.vPuwUtUDNH8uUiAD9XeUfOyZL2ZeX98G2S', 'Tanish Patel', 1, 1, '2026-09-13T19:27:05.908115+00:00', '2026-09-14 00:54:32', '2026-09-14 00:57:05'),
(6, 'faculty2@iict.example', '$2b$12$/r6ArUANgM7GcXfLGf15/uESXkSxspNImwnc9bz5JRzQyR5KHj.MO', 'Prof. Anita Rao', 1, 1, NULL, '2026-09-14 00:56:19', '2026-09-14 00:56:19');

-- --------------------------------------------------------

--
-- Table structure for table `user_roles`
--

CREATE TABLE `user_roles` (
  `id` int(11) NOT NULL,
  `user_id` int(11) NOT NULL,
  `role_id` int(11) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

--
-- Dumping data for table `user_roles`
--

INSERT INTO `user_roles` (`id`, `user_id`, `role_id`) VALUES
(1, 1, 5),
(2, 2, 3),
(3, 3, 4),
(4, 4, 2),
(5, 5, 1),
(6, 6, 2);

--
-- Indexes for dumped tables
--

--
-- Indexes for table `ai_jobs`
--
ALTER TABLE `ai_jobs`
  ADD PRIMARY KEY (`id`);

--
-- Indexes for table `ai_provider_configs`
--
ALTER TABLE `ai_provider_configs`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `provider_code` (`provider_code`);

--
-- Indexes for table `approval_history`
--
ALTER TABLE `approval_history`
  ADD PRIMARY KEY (`id`),
  ADD KEY `approval_request_id` (`approval_request_id`),
  ADD KEY `actor_id` (`actor_id`);

--
-- Indexes for table `approval_requests`
--
ALTER TABLE `approval_requests`
  ADD PRIMARY KEY (`id`),
  ADD KEY `submitted_by` (`submitted_by`),
  ADD KEY `reviewer_id` (`reviewer_id`);

--
-- Indexes for table `audit_logs`
--
ALTER TABLE `audit_logs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `actor_user_id` (`actor_user_id`);

--
-- Indexes for table `batches`
--
ALTER TABLE `batches`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_batch_code_per_program` (`program_id`,`code`),
  ADD KEY `current_teacher_id` (`current_teacher_id`);

--
-- Indexes for table `batch_assignment_logs`
--
ALTER TABLE `batch_assignment_logs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `batch_id` (`batch_id`),
  ADD KEY `teacher_id` (`teacher_id`),
  ADD KEY `previous_teacher_id` (`previous_teacher_id`),
  ADD KEY `performed_by_user_id` (`performed_by_user_id`);

--
-- Indexes for table `certifications`
--
ALTER TABLE `certifications`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`),
  ADD KEY `proof_asset_id` (`proof_asset_id`);

--
-- Indexes for table `companies`
--
ALTER TABLE `companies`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `name` (`name`);

--
-- Indexes for table `configurations`
--
ALTER TABLE `configurations`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `key` (`key`);

--
-- Indexes for table `extraction_runs`
--
ALTER TABLE `extraction_runs`
  ADD PRIMARY KEY (`id`),
  ADD KEY `job_source_id` (`job_source_id`);

--
-- Indexes for table `file_assets`
--
ALTER TABLE `file_assets`
  ADD PRIMARY KEY (`id`),
  ADD KEY `owner_user_id` (`owner_user_id`);

--
-- Indexes for table `jobs`
--
ALTER TABLE `jobs`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `external_id_hash` (`external_id_hash`),
  ADD KEY `company_id` (`company_id`),
  ADD KEY `job_source_id` (`job_source_id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `job_match_results`
--
ALTER TABLE `job_match_results`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`),
  ADD KEY `job_id` (`job_id`);

--
-- Indexes for table `job_skills`
--
ALTER TABLE `job_skills`
  ADD PRIMARY KEY (`id`),
  ADD KEY `job_id` (`job_id`),
  ADD KEY `skill_id` (`skill_id`);

--
-- Indexes for table `job_sources`
--
ALTER TABLE `job_sources`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `link_verification_results`
--
ALTER TABLE `link_verification_results`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`);

--
-- Indexes for table `notifications`
--
ALTER TABLE `notifications`
  ADD PRIMARY KEY (`id`),
  ADD KEY `user_id` (`user_id`);

--
-- Indexes for table `permissions`
--
ALTER TABLE `permissions`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `code` (`code`);

--
-- Indexes for table `placement_preferences`
--
ALTER TABLE `placement_preferences`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `student_id` (`student_id`);

--
-- Indexes for table `portfolio_generations`
--
ALTER TABLE `portfolio_generations`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`);

--
-- Indexes for table `professional_profiles`
--
ALTER TABLE `professional_profiles`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `student_id` (`student_id`);

--
-- Indexes for table `programs`
--
ALTER TABLE `programs`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `code` (`code`),
  ADD KEY `cover_image_asset_id` (`cover_image_asset_id`);

--
-- Indexes for table `program_careers`
--
ALTER TABLE `program_careers`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `program_declaration_lines`
--
ALTER TABLE `program_declaration_lines`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `program_enrollment_steps`
--
ALTER TABLE `program_enrollment_steps`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `program_features`
--
ALTER TABLE `program_features`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `program_objectives`
--
ALTER TABLE `program_objectives`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `program_opportunity_categories`
--
ALTER TABLE `program_opportunity_categories`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `program_opportunity_roles`
--
ALTER TABLE `program_opportunity_roles`
  ADD PRIMARY KEY (`id`),
  ADD KEY `category_id` (`category_id`);

--
-- Indexes for table `program_projects`
--
ALTER TABLE `program_projects`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `program_required_links`
--
ALTER TABLE `program_required_links`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_program_link` (`program_id`,`link_type`);

--
-- Indexes for table `program_skills`
--
ALTER TABLE `program_skills`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_program_skill` (`program_id`,`skill_id`),
  ADD KEY `skill_id` (`skill_id`);

--
-- Indexes for table `program_usps`
--
ALTER TABLE `program_usps`
  ADD PRIMARY KEY (`id`),
  ADD KEY `program_id` (`program_id`);

--
-- Indexes for table `project_skills`
--
ALTER TABLE `project_skills`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_project_skill` (`project_id`,`skill_id`),
  ADD KEY `skill_id` (`skill_id`);

--
-- Indexes for table `resumes`
--
ALTER TABLE `resumes`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`),
  ADD KEY `file_asset_id` (`file_asset_id`);

--
-- Indexes for table `resume_extractions`
--
ALTER TABLE `resume_extractions`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`),
  ADD KEY `resume_id` (`resume_id`),
  ADD KEY `ai_job_id` (`ai_job_id`);

--
-- Indexes for table `roles`
--
ALTER TABLE `roles`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `code` (`code`);

--
-- Indexes for table `role_permissions`
--
ALTER TABLE `role_permissions`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_role_permission` (`role_id`,`permission_id`),
  ADD KEY `permission_id` (`permission_id`);

--
-- Indexes for table `roster_import_batches`
--
ALTER TABLE `roster_import_batches`
  ADD PRIMARY KEY (`id`),
  ADD KEY `uploaded_by` (`uploaded_by`);

--
-- Indexes for table `skills`
--
ALTER TABLE `skills`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `code` (`code`);

--
-- Indexes for table `student_awards`
--
ALTER TABLE `student_awards`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`);

--
-- Indexes for table `student_declaration_acceptance`
--
ALTER TABLE `student_declaration_acceptance`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_student_declaration` (`student_id`,`declaration_line_id`),
  ADD KEY `declaration_line_id` (`declaration_line_id`);

--
-- Indexes for table `student_education`
--
ALTER TABLE `student_education`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`);

--
-- Indexes for table `student_experience`
--
ALTER TABLE `student_experience`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`);

--
-- Indexes for table `student_job_applications`
--
ALTER TABLE `student_job_applications`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`),
  ADD KEY `job_id` (`job_id`);

--
-- Indexes for table `student_profiles`
--
ALTER TABLE `student_profiles`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_student_code` (`student_code`),
  ADD UNIQUE KEY `user_id` (`user_id`),
  ADD KEY `program_id` (`program_id`),
  ADD KEY `batch_id` (`batch_id`),
  ADD KEY `profile_photo_asset_id` (`profile_photo_asset_id`);

--
-- Indexes for table `student_projects`
--
ALTER TABLE `student_projects`
  ADD PRIMARY KEY (`id`),
  ADD KEY `student_id` (`student_id`),
  ADD KEY `program_project_id` (`program_project_id`);

--
-- Indexes for table `student_skills`
--
ALTER TABLE `student_skills`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_student_skill` (`student_id`,`skill_id`,`kind`),
  ADD KEY `skill_id` (`skill_id`);

--
-- Indexes for table `teachers`
--
ALTER TABLE `teachers`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `user_id` (`user_id`);

--
-- Indexes for table `users`
--
ALTER TABLE `users`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `email` (`email`),
  ADD UNIQUE KEY `ix_users_email` (`email`);

--
-- Indexes for table `user_roles`
--
ALTER TABLE `user_roles`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `uq_user_role` (`user_id`,`role_id`),
  ADD KEY `role_id` (`role_id`);

--
-- AUTO_INCREMENT for dumped tables
--

--
-- AUTO_INCREMENT for table `ai_jobs`
--
ALTER TABLE `ai_jobs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `ai_provider_configs`
--
ALTER TABLE `ai_provider_configs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `approval_history`
--
ALTER TABLE `approval_history`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `approval_requests`
--
ALTER TABLE `approval_requests`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `audit_logs`
--
ALTER TABLE `audit_logs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `batches`
--
ALTER TABLE `batches`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=7;

--
-- AUTO_INCREMENT for table `batch_assignment_logs`
--
ALTER TABLE `batch_assignment_logs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=2;

--
-- AUTO_INCREMENT for table `certifications`
--
ALTER TABLE `certifications`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `companies`
--
ALTER TABLE `companies`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `configurations`
--
ALTER TABLE `configurations`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=2;

--
-- AUTO_INCREMENT for table `extraction_runs`
--
ALTER TABLE `extraction_runs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `file_assets`
--
ALTER TABLE `file_assets`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `jobs`
--
ALTER TABLE `jobs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `job_match_results`
--
ALTER TABLE `job_match_results`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `job_skills`
--
ALTER TABLE `job_skills`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `job_sources`
--
ALTER TABLE `job_sources`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=2;

--
-- AUTO_INCREMENT for table `link_verification_results`
--
ALTER TABLE `link_verification_results`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `notifications`
--
ALTER TABLE `notifications`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `permissions`
--
ALTER TABLE `permissions`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=31;

--
-- AUTO_INCREMENT for table `placement_preferences`
--
ALTER TABLE `placement_preferences`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `portfolio_generations`
--
ALTER TABLE `portfolio_generations`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `professional_profiles`
--
ALTER TABLE `professional_profiles`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `programs`
--
ALTER TABLE `programs`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=3;

--
-- AUTO_INCREMENT for table `program_careers`
--
ALTER TABLE `program_careers`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=7;

--
-- AUTO_INCREMENT for table `program_declaration_lines`
--
ALTER TABLE `program_declaration_lines`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=4;

--
-- AUTO_INCREMENT for table `program_enrollment_steps`
--
ALTER TABLE `program_enrollment_steps`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `program_features`
--
ALTER TABLE `program_features`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `program_objectives`
--
ALTER TABLE `program_objectives`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `program_opportunity_categories`
--
ALTER TABLE `program_opportunity_categories`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `program_opportunity_roles`
--
ALTER TABLE `program_opportunity_roles`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `program_projects`
--
ALTER TABLE `program_projects`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=3;

--
-- AUTO_INCREMENT for table `program_required_links`
--
ALTER TABLE `program_required_links`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=4;

--
-- AUTO_INCREMENT for table `program_skills`
--
ALTER TABLE `program_skills`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=9;

--
-- AUTO_INCREMENT for table `program_usps`
--
ALTER TABLE `program_usps`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `project_skills`
--
ALTER TABLE `project_skills`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `resumes`
--
ALTER TABLE `resumes`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `resume_extractions`
--
ALTER TABLE `resume_extractions`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `roles`
--
ALTER TABLE `roles`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=6;

--
-- AUTO_INCREMENT for table `role_permissions`
--
ALTER TABLE `role_permissions`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=82;

--
-- AUTO_INCREMENT for table `roster_import_batches`
--
ALTER TABLE `roster_import_batches`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `skills`
--
ALTER TABLE `skills`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=9;

--
-- AUTO_INCREMENT for table `student_awards`
--
ALTER TABLE `student_awards`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `student_declaration_acceptance`
--
ALTER TABLE `student_declaration_acceptance`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `student_education`
--
ALTER TABLE `student_education`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `student_experience`
--
ALTER TABLE `student_experience`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `student_job_applications`
--
ALTER TABLE `student_job_applications`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `student_profiles`
--
ALTER TABLE `student_profiles`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=2;

--
-- AUTO_INCREMENT for table `student_projects`
--
ALTER TABLE `student_projects`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `student_skills`
--
ALTER TABLE `student_skills`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT for table `teachers`
--
ALTER TABLE `teachers`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=3;

--
-- AUTO_INCREMENT for table `users`
--
ALTER TABLE `users`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=7;

--
-- AUTO_INCREMENT for table `user_roles`
--
ALTER TABLE `user_roles`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=7;

--
-- Constraints for dumped tables
--

--
-- Constraints for table `approval_history`
--
ALTER TABLE `approval_history`
  ADD CONSTRAINT `approval_history_ibfk_1` FOREIGN KEY (`approval_request_id`) REFERENCES `approval_requests` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `approval_history_ibfk_2` FOREIGN KEY (`actor_id`) REFERENCES `users` (`id`);

--
-- Constraints for table `approval_requests`
--
ALTER TABLE `approval_requests`
  ADD CONSTRAINT `approval_requests_ibfk_1` FOREIGN KEY (`submitted_by`) REFERENCES `users` (`id`),
  ADD CONSTRAINT `approval_requests_ibfk_2` FOREIGN KEY (`reviewer_id`) REFERENCES `users` (`id`);

--
-- Constraints for table `audit_logs`
--
ALTER TABLE `audit_logs`
  ADD CONSTRAINT `audit_logs_ibfk_1` FOREIGN KEY (`actor_user_id`) REFERENCES `users` (`id`);

--
-- Constraints for table `batches`
--
ALTER TABLE `batches`
  ADD CONSTRAINT `batches_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `batches_ibfk_2` FOREIGN KEY (`current_teacher_id`) REFERENCES `teachers` (`id`) ON DELETE SET NULL;

--
-- Constraints for table `batch_assignment_logs`
--
ALTER TABLE `batch_assignment_logs`
  ADD CONSTRAINT `batch_assignment_logs_ibfk_1` FOREIGN KEY (`batch_id`) REFERENCES `batches` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `batch_assignment_logs_ibfk_2` FOREIGN KEY (`teacher_id`) REFERENCES `teachers` (`id`) ON DELETE SET NULL,
  ADD CONSTRAINT `batch_assignment_logs_ibfk_3` FOREIGN KEY (`previous_teacher_id`) REFERENCES `teachers` (`id`) ON DELETE SET NULL,
  ADD CONSTRAINT `batch_assignment_logs_ibfk_4` FOREIGN KEY (`performed_by_user_id`) REFERENCES `users` (`id`);

--
-- Constraints for table `certifications`
--
ALTER TABLE `certifications`
  ADD CONSTRAINT `certifications_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `certifications_ibfk_2` FOREIGN KEY (`proof_asset_id`) REFERENCES `file_assets` (`id`);

--
-- Constraints for table `extraction_runs`
--
ALTER TABLE `extraction_runs`
  ADD CONSTRAINT `extraction_runs_ibfk_1` FOREIGN KEY (`job_source_id`) REFERENCES `job_sources` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `file_assets`
--
ALTER TABLE `file_assets`
  ADD CONSTRAINT `file_assets_ibfk_1` FOREIGN KEY (`owner_user_id`) REFERENCES `users` (`id`);

--
-- Constraints for table `jobs`
--
ALTER TABLE `jobs`
  ADD CONSTRAINT `jobs_ibfk_1` FOREIGN KEY (`company_id`) REFERENCES `companies` (`id`),
  ADD CONSTRAINT `jobs_ibfk_2` FOREIGN KEY (`job_source_id`) REFERENCES `job_sources` (`id`),
  ADD CONSTRAINT `jobs_ibfk_3` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`);

--
-- Constraints for table `job_match_results`
--
ALTER TABLE `job_match_results`
  ADD CONSTRAINT `job_match_results_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `job_match_results_ibfk_2` FOREIGN KEY (`job_id`) REFERENCES `jobs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `job_skills`
--
ALTER TABLE `job_skills`
  ADD CONSTRAINT `job_skills_ibfk_1` FOREIGN KEY (`job_id`) REFERENCES `jobs` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `job_skills_ibfk_2` FOREIGN KEY (`skill_id`) REFERENCES `skills` (`id`);

--
-- Constraints for table `job_sources`
--
ALTER TABLE `job_sources`
  ADD CONSTRAINT `job_sources_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `link_verification_results`
--
ALTER TABLE `link_verification_results`
  ADD CONSTRAINT `link_verification_results_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `notifications`
--
ALTER TABLE `notifications`
  ADD CONSTRAINT `notifications_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `placement_preferences`
--
ALTER TABLE `placement_preferences`
  ADD CONSTRAINT `placement_preferences_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `portfolio_generations`
--
ALTER TABLE `portfolio_generations`
  ADD CONSTRAINT `portfolio_generations_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `professional_profiles`
--
ALTER TABLE `professional_profiles`
  ADD CONSTRAINT `professional_profiles_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `programs`
--
ALTER TABLE `programs`
  ADD CONSTRAINT `programs_ibfk_1` FOREIGN KEY (`cover_image_asset_id`) REFERENCES `file_assets` (`id`);

--
-- Constraints for table `program_careers`
--
ALTER TABLE `program_careers`
  ADD CONSTRAINT `program_careers_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_declaration_lines`
--
ALTER TABLE `program_declaration_lines`
  ADD CONSTRAINT `program_declaration_lines_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_enrollment_steps`
--
ALTER TABLE `program_enrollment_steps`
  ADD CONSTRAINT `program_enrollment_steps_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_features`
--
ALTER TABLE `program_features`
  ADD CONSTRAINT `program_features_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_objectives`
--
ALTER TABLE `program_objectives`
  ADD CONSTRAINT `program_objectives_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_opportunity_categories`
--
ALTER TABLE `program_opportunity_categories`
  ADD CONSTRAINT `program_opportunity_categories_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_opportunity_roles`
--
ALTER TABLE `program_opportunity_roles`
  ADD CONSTRAINT `program_opportunity_roles_ibfk_1` FOREIGN KEY (`category_id`) REFERENCES `program_opportunity_categories` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_projects`
--
ALTER TABLE `program_projects`
  ADD CONSTRAINT `program_projects_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_required_links`
--
ALTER TABLE `program_required_links`
  ADD CONSTRAINT `program_required_links_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_skills`
--
ALTER TABLE `program_skills`
  ADD CONSTRAINT `program_skills_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `program_skills_ibfk_2` FOREIGN KEY (`skill_id`) REFERENCES `skills` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `program_usps`
--
ALTER TABLE `program_usps`
  ADD CONSTRAINT `program_usps_ibfk_1` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `project_skills`
--
ALTER TABLE `project_skills`
  ADD CONSTRAINT `project_skills_ibfk_1` FOREIGN KEY (`project_id`) REFERENCES `student_projects` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `project_skills_ibfk_2` FOREIGN KEY (`skill_id`) REFERENCES `skills` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `resumes`
--
ALTER TABLE `resumes`
  ADD CONSTRAINT `resumes_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `resumes_ibfk_2` FOREIGN KEY (`file_asset_id`) REFERENCES `file_assets` (`id`);

--
-- Constraints for table `resume_extractions`
--
ALTER TABLE `resume_extractions`
  ADD CONSTRAINT `resume_extractions_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `resume_extractions_ibfk_2` FOREIGN KEY (`resume_id`) REFERENCES `resumes` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `resume_extractions_ibfk_3` FOREIGN KEY (`ai_job_id`) REFERENCES `ai_jobs` (`id`);

--
-- Constraints for table `role_permissions`
--
ALTER TABLE `role_permissions`
  ADD CONSTRAINT `role_permissions_ibfk_1` FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `role_permissions_ibfk_2` FOREIGN KEY (`permission_id`) REFERENCES `permissions` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `roster_import_batches`
--
ALTER TABLE `roster_import_batches`
  ADD CONSTRAINT `roster_import_batches_ibfk_1` FOREIGN KEY (`uploaded_by`) REFERENCES `users` (`id`);

--
-- Constraints for table `student_awards`
--
ALTER TABLE `student_awards`
  ADD CONSTRAINT `student_awards_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `student_declaration_acceptance`
--
ALTER TABLE `student_declaration_acceptance`
  ADD CONSTRAINT `student_declaration_acceptance_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `student_declaration_acceptance_ibfk_2` FOREIGN KEY (`declaration_line_id`) REFERENCES `program_declaration_lines` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `student_education`
--
ALTER TABLE `student_education`
  ADD CONSTRAINT `student_education_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `student_experience`
--
ALTER TABLE `student_experience`
  ADD CONSTRAINT `student_experience_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `student_job_applications`
--
ALTER TABLE `student_job_applications`
  ADD CONSTRAINT `student_job_applications_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `student_job_applications_ibfk_2` FOREIGN KEY (`job_id`) REFERENCES `jobs` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `student_profiles`
--
ALTER TABLE `student_profiles`
  ADD CONSTRAINT `student_profiles_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `student_profiles_ibfk_2` FOREIGN KEY (`program_id`) REFERENCES `programs` (`id`),
  ADD CONSTRAINT `student_profiles_ibfk_3` FOREIGN KEY (`batch_id`) REFERENCES `batches` (`id`),
  ADD CONSTRAINT `student_profiles_ibfk_4` FOREIGN KEY (`profile_photo_asset_id`) REFERENCES `file_assets` (`id`);

--
-- Constraints for table `student_projects`
--
ALTER TABLE `student_projects`
  ADD CONSTRAINT `student_projects_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `student_projects_ibfk_2` FOREIGN KEY (`program_project_id`) REFERENCES `program_projects` (`id`);

--
-- Constraints for table `student_skills`
--
ALTER TABLE `student_skills`
  ADD CONSTRAINT `student_skills_ibfk_1` FOREIGN KEY (`student_id`) REFERENCES `student_profiles` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `student_skills_ibfk_2` FOREIGN KEY (`skill_id`) REFERENCES `skills` (`id`);

--
-- Constraints for table `teachers`
--
ALTER TABLE `teachers`
  ADD CONSTRAINT `teachers_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE;

--
-- Constraints for table `user_roles`
--
ALTER TABLE `user_roles`
  ADD CONSTRAINT `user_roles_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  ADD CONSTRAINT `user_roles_ibfk_2` FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`) ON DELETE CASCADE;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
