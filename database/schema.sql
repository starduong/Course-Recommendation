-- DDL sinh tự động từ app/db/models.py (python -m scripts.init_db)
-- PostgreSQL 17 + pgvector

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE courses (
	id SERIAL NOT NULL, 
	course_key VARCHAR(40) NOT NULL, 
	vector_index INTEGER NOT NULL, 
	slug VARCHAR(200) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	description TEXT, 
	content TEXT, 
	n_modules INTEGER, 
	n_lessons INTEGER, 
	learning_objectives TEXT, 
	skills_text TEXT, 
	required_skills_text TEXT, 
	recommended_background TEXT, 
	prerequisite_raw TEXT, 
	prerequisite_source VARCHAR(30), 
	level VARCHAR(20), 
	language VARCHAR(10), 
	domain VARCHAR(300), 
	subdomain VARCHAR(300), 
	specialization VARCHAR(300), 
	series VARCHAR(300), 
	series_order INTEGER, 
	selection_group VARCHAR(20), 
	partner VARCHAR(300), 
	instructors VARCHAR(1000), 
	duration_hours FLOAT, 
	rating FLOAT, 
	rating_count INTEGER, 
	review_count INTEGER, 
	enrollment_count INTEGER, 
	learners_in_data INTEGER NOT NULL, 
	in_specialization BOOLEAN NOT NULL, 
	embedding_text TEXT, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (course_key), 
	UNIQUE (vector_index), 
	UNIQUE (slug)
);

CREATE INDEX ix_courses_level ON courses (level);

CREATE INDEX ix_courses_series ON courses (series, series_order);

CREATE TABLE model_registry (
	id SERIAL NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	version VARCHAR(30) NOT NULL, 
	file_name VARCHAR(200) NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	info TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_model_version UNIQUE (name, version)
);

CREATE TABLE skills (
	id SERIAL NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE users (
	id SERIAL NOT NULL, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(100), 
	full_name VARCHAR(150) NOT NULL, 
	role VARCHAR(10) NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	is_dataset_user BOOLEAN NOT NULL, 
	dataset_user_id BIGINT, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	last_login_at TIMESTAMP WITHOUT TIME ZONE, 
	PRIMARY KEY (id), 
	UNIQUE (email)
);

CREATE INDEX ix_users_dataset_user_id ON users (dataset_user_id);

CREATE INDEX ix_users_role ON users (role);

CREATE TABLE activity_logs (
	id BIGSERIAL NOT NULL, 
	user_id INTEGER, 
	event_type VARCHAR(30) NOT NULL, 
	course_id INTEGER, 
	detail VARCHAR(1000), 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE INDEX ix_activity_type_time ON activity_logs (event_type, created_at);

CREATE INDEX ix_activity_user_time ON activity_logs (user_id, created_at);

CREATE TABLE course_categories (
	course_id INTEGER NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	name VARCHAR(150) NOT NULL, 
	PRIMARY KEY (course_id, kind, name), 
	FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE
);

CREATE INDEX ix_course_categories_name ON course_categories (kind, name);

CREATE TABLE course_embeddings (
	course_id INTEGER NOT NULL, 
	model_name VARCHAR(100) NOT NULL, 
	dim INTEGER NOT NULL, 
	vector VECTOR(1024) NOT NULL, 
	norm FLOAT NOT NULL, 
	artifact_sha256 VARCHAR(64) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (course_id, model_name), 
	FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE
);

CREATE TABLE course_skills (
	course_id INTEGER NOT NULL, 
	skill_id INTEGER NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	PRIMARY KEY (course_id, skill_id, kind), 
	FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE, 
	FOREIGN KEY(skill_id) REFERENCES skills (id) ON DELETE CASCADE
);

CREATE INDEX ix_course_skills_skill ON course_skills (skill_id, kind);

CREATE TABLE interactions (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	status VARCHAR(12) NOT NULL, 
	rating INTEGER, 
	interaction_date DATE NOT NULL, 
	source VARCHAR(10) NOT NULL, 
	dataset_split VARCHAR(5), 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_interaction_user_course UNIQUE (user_id, course_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE INDEX ix_interactions_course ON interactions (course_id);

CREATE TABLE learner_profiles (
	user_id INTEGER NOT NULL, 
	field_of_study VARCHAR(255), 
	interests VARCHAR(1000), 
	career_goal VARCHAR(255), 
	education_level VARCHAR(100), 
	current_knowledge TEXT, 
	learning_goals TEXT, 
	learning_history_note TEXT, 
	profile_text TEXT, 
	profile_vector VECTOR(1024), 
	career_vector VECTOR(1024), 
	vector_model VARCHAR(100), 
	vector_dim INTEGER, 
	vector_updated_at TIMESTAMP WITHOUT TIME ZONE, 
	onboarding_completed BOOLEAN NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE llm_explanations (
	id BIGSERIAL NOT NULL, 
	cache_key VARCHAR(64) NOT NULL, 
	course_id INTEGER NOT NULL, 
	model VARCHAR(60) NOT NULL, 
	prompt_version VARCHAR(20) NOT NULL, 
	summary TEXT NOT NULL, 
	bullets TEXT NOT NULL, 
	latency_ms FLOAT NOT NULL, 
	hits INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	last_used_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (cache_key), 
	FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE
);

CREATE INDEX ix_llmexpl_course ON llm_explanations (course_id);

CREATE INDEX ix_llmexpl_last_used ON llm_explanations (last_used_at);

CREATE TABLE profile_skills (
	id SERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	skill_name VARCHAR(200) NOT NULL, 
	level VARCHAR(20), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_profile_skill UNIQUE (user_id, kind, skill_name), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE recommendation_runs (
	id BIGSERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	preset VARCHAR(30) NOT NULL, 
	weights VARCHAR(400) NOT NULL, 
	n_history INTEGER NOT NULL, 
	n_candidates INTEGER NOT NULL, 
	has_profile_vector BOOLEAN NOT NULL, 
	ncf_available BOOLEAN NOT NULL, 
	latency_ms FLOAT NOT NULL, 
	artifact_version VARCHAR(30) NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_recruns_user_time ON recommendation_runs (user_id, created_at);

CREATE TABLE saved_courses (
	user_id INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (user_id, course_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE TABLE search_logs (
	id BIGSERIAL NOT NULL, 
	user_id INTEGER, 
	query VARCHAR(1000) NOT NULL, 
	mode VARCHAR(10) NOT NULL, 
	top_k INTEGER NOT NULL, 
	n_results INTEGER NOT NULL, 
	top_course_ids VARCHAR(400), 
	latency_ms FLOAT NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_search_user_time ON search_logs (user_id, created_at);

CREATE TABLE recommendation_items (
	run_id BIGINT NOT NULL, 
	rank INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	score FLOAT NOT NULL, 
	components VARCHAR(1000) NOT NULL, 
	facts TEXT, 
	PRIMARY KEY (run_id, rank), 
	FOREIGN KEY(run_id) REFERENCES recommendation_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);
