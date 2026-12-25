-- DDL sinh tự động từ app/db/models.py (python -m scripts.init_db)
-- PostgreSQL 17 + pgvector

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE cip_programs (
	code VARCHAR(7) NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	definition TEXT NOT NULL, 
	series_code VARCHAR(5) NOT NULL, 
	series_title VARCHAR(255) NOT NULL, 
	family_code VARCHAR(2) NOT NULL, 
	family_title VARCHAR(255) NOT NULL, 
	action VARCHAR(30), 
	cross_references TEXT, 
	examples TEXT, 
	selectable BOOLEAN NOT NULL, 
	vector VECTOR(1024), 
	PRIMARY KEY (code)
);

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
	partner VARCHAR(300), 
	instructors VARCHAR(1000), 
	duration_hours FLOAT, 
	rating FLOAT, 
	rating_count INTEGER, 
	review_count INTEGER, 
	enrollment_count INTEGER, 
	learners_in_data INTEGER NOT NULL, 
	in_specialization BOOLEAN NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (course_key), 
	UNIQUE (vector_index), 
	UNIQUE (slug)
);

CREATE INDEX ix_courses_level ON courses (level);

CREATE INDEX ix_courses_series ON courses (series, series_order);

CREATE TABLE data_versions (
	name VARCHAR(40) NOT NULL, 
	version BIGINT NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (name)
);

CREATE TABLE rec_model_versions (
	id SERIAL NOT NULL, 
	version VARCHAR(60) NOT NULL, 
	method VARCHAR(120) NOT NULL, 
	embedding_model VARCHAR(100) NOT NULL, 
	embedding_dim INTEGER NOT NULL, 
	bm25_k1 FLOAT NOT NULL, 
	bm25_b FLOAT NOT NULL, 
	vocab_size INTEGER NOT NULL, 
	vocab TEXT[] NOT NULL, 
	features JSONB NOT NULL, 
	tokenizer JSONB NOT NULL, 
	config JSONB NOT NULL, 
	metrics JSONB NOT NULL, 
	artifact_dir VARCHAR(300) NOT NULL, 
	artifact_sha256 JSONB NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_rec_model_vocab_size CHECK (cardinality(vocab) = vocab_size), 
	CONSTRAINT ck_rec_model_embedding_dim CHECK (embedding_dim = 1024), 
	UNIQUE (version)
);

CREATE UNIQUE INDEX ux_rec_model_active ON rec_model_versions (is_active) WHERE is_active;

CREATE TABLE soc_major_groups (
	code VARCHAR(7) NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	PRIMARY KEY (code)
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
	CONSTRAINT ck_user_role CHECK (role IN ('user', 'admin')), 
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

CREATE INDEX ix_activity_logs_course ON activity_logs (course_id);

CREATE INDEX ix_activity_type_time ON activity_logs (event_type, created_at);

CREATE INDEX ix_activity_user_time ON activity_logs (user_id, created_at);

CREATE TABLE course_chunks (
	id SERIAL NOT NULL, 
	course_id INTEGER NOT NULL, 
	chunk_key VARCHAR(12) NOT NULL, 
	content TEXT NOT NULL, 
	n_chars INTEGER NOT NULL, 
	content_sha1 VARCHAR(40) NOT NULL, 
	embedding VECTOR(1024), 
	bm25 SPARSEVEC, 
	bm25_doc_len FLOAT, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_course_chunk UNIQUE (course_id, chunk_key), 
	CONSTRAINT ck_course_chunk_key CHECK (chunk_key IN ('title', 'skills', 'learn', 'prereq', 'description', 'syllabus')), 
	CONSTRAINT ck_course_chunk_nonempty CHECK (length(content) > 0), 
	CONSTRAINT ck_course_chunk_bm25 CHECK ((bm25 IS NULL) = (bm25_doc_len IS NULL)), 
	FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE
);

CREATE INDEX ix_course_chunks_key ON course_chunks (chunk_key);

CREATE TABLE course_tags (
	course_id INTEGER NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	PRIMARY KEY (course_id, kind, name), 
	CONSTRAINT ck_course_tag_kind CHECK (kind IN ('gained', 'required', 'domain', 'subdomain')), 
	FOREIGN KEY(course_id) REFERENCES courses (id) ON DELETE CASCADE
);

CREATE INDEX ix_course_tags_kind_name ON course_tags (kind, name);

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
	CONSTRAINT ck_interaction_status CHECK (status IN ('completed', 'not_learned')), 
	CONSTRAINT ck_interaction_source CHECK (source IN ('dataset', 'web')), 
	CONSTRAINT ck_interaction_split CHECK (dataset_split IS NULL OR dataset_split IN ('train', 'val', 'test', 'cf')), 
	CONSTRAINT ck_interaction_rating CHECK (rating IS NULL OR rating BETWEEN 0 AND 5), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE INDEX ix_interactions_course ON interactions (course_id);

CREATE TABLE learner_profile_chunks (
	user_id INTEGER NOT NULL, 
	chunk_key VARCHAR(12) NOT NULL, 
	content TEXT NOT NULL, 
	content_sha1 VARCHAR(40) NOT NULL, 
	source VARCHAR(60) NOT NULL, 
	embedding VECTOR(1024), 
	updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (user_id, chunk_key), 
	CONSTRAINT ck_profile_chunk_key CHECK (chunk_key IN ('field', 'career', 'interests', 'field_2', 'field_3', 'field_4', 'field_5', 'career_2', 'career_3', 'career_4', 'career_5')), 
	CONSTRAINT ck_profile_chunk_nonempty CHECK (length(content) > 0), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE onet_occupations (
	code VARCHAR(10) NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	description TEXT, 
	soc_detailed VARCHAR(7) NOT NULL, 
	soc_major VARCHAR(7) NOT NULL, 
	vector_doc VECTOR(1024), 
	vector_title VECTOR(1024), 
	PRIMARY KEY (code), 
	FOREIGN KEY(soc_major) REFERENCES soc_major_groups (code)
);

CREATE INDEX ix_onet_occupations_major ON onet_occupations (soc_major);

CREATE TABLE recommendation_runs (
	id BIGSERIAL NOT NULL, 
	user_id INTEGER NOT NULL, 
	preset VARCHAR(30) NOT NULL, 
	weights JSONB NOT NULL, 
	n_history INTEGER NOT NULL, 
	n_candidates INTEGER NOT NULL, 
	has_profile_vector BOOLEAN NOT NULL, 
	ncf_available BOOLEAN NOT NULL, 
	latency_ms FLOAT NOT NULL, 
	timings JSONB, 
	artifact_version VARCHAR(60) NOT NULL, 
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

CREATE INDEX ix_saved_courses_course ON saved_courses (course_id);

CREATE TABLE learner_profiles (
	user_id INTEGER NOT NULL, 
	field_of_study VARCHAR(255), 
	interests VARCHAR(1000), 
	career_goal VARCHAR(255), 
	field_cip_code VARCHAR(7), 
	career_onet_code VARCHAR(10), 
	career_soc_major VARCHAR(7), 
	field_input VARCHAR(255), 
	career_input VARCHAR(255), 
	field_match VARCHAR(20), 
	career_match VARCHAR(20), 
	onboarding_completed BOOLEAN NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (user_id), 
	CONSTRAINT ck_profile_cip_format CHECK (field_cip_code IS NULL OR field_cip_code ~ '^[0-9]{2}\.[0-9]{4}$'), 
	CONSTRAINT ck_profile_onet_major CHECK (career_onet_code IS NULL OR career_soc_major = left(career_onet_code, 2) || '-0000'), 
	CONSTRAINT ck_profile_field_coded CHECK (field_of_study IS NULL OR field_cip_code IS NOT NULL), 
	CONSTRAINT ck_profile_career_onet CHECK (career_goal IS NULL OR career_onet_code IS NOT NULL), 
	CONSTRAINT ck_profile_major_from_onet CHECK (career_soc_major IS NULL OR career_onet_code IS NOT NULL), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(field_cip_code) REFERENCES cip_programs (code), 
	FOREIGN KEY(career_onet_code) REFERENCES onet_occupations (code), 
	FOREIGN KEY(career_soc_major) REFERENCES soc_major_groups (code)
);

CREATE INDEX ix_learner_profiles_cip ON learner_profiles (field_cip_code);

CREATE INDEX ix_learner_profiles_onet ON learner_profiles (career_onet_code);

CREATE INDEX ix_learner_profiles_soc_major ON learner_profiles (career_soc_major);

CREATE TABLE onet_alt_titles (
	id SERIAL NOT NULL, 
	onet_code VARCHAR(10) NOT NULL, 
	title VARCHAR(255) NOT NULL, 
	title_key VARCHAR(255) NOT NULL, 
	vector HALFVEC(1024), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_onet_alt_title UNIQUE (onet_code, title), 
	FOREIGN KEY(onet_code) REFERENCES onet_occupations (code) ON DELETE CASCADE
);

CREATE INDEX ix_onet_alt_titles_key ON onet_alt_titles (title_key);

CREATE TABLE recommendation_items (
	run_id BIGINT NOT NULL, 
	rank INTEGER NOT NULL, 
	course_id INTEGER NOT NULL, 
	score FLOAT NOT NULL, 
	components JSONB NOT NULL, 
	PRIMARY KEY (run_id, rank), 
	FOREIGN KEY(run_id) REFERENCES recommendation_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(course_id) REFERENCES courses (id)
);

CREATE INDEX ix_recitems_course ON recommendation_items (course_id);

CREATE TABLE taxonomy_aliases (
	id SERIAL NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	key VARCHAR(255) NOT NULL, 
	raw_example VARCHAR(255), 
	cip_code VARCHAR(7), 
	onet_code VARCHAR(10), 
	soc_major VARCHAR(7), 
	method VARCHAR(20) NOT NULL, 
	needs_review BOOLEAN NOT NULL, 
	n_learners INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_taxonomy_alias UNIQUE (kind, key), 
	CONSTRAINT ck_taxonomy_alias_kind CHECK (kind IN ('field', 'career')), 
	FOREIGN KEY(cip_code) REFERENCES cip_programs (code), 
	FOREIGN KEY(onet_code) REFERENCES onet_occupations (code), 
	FOREIGN KEY(soc_major) REFERENCES soc_major_groups (code)
);

CREATE INDEX ix_taxonomy_aliases_cip ON taxonomy_aliases (cip_code);

CREATE INDEX ix_taxonomy_aliases_major ON taxonomy_aliases (soc_major);

CREATE INDEX ix_taxonomy_aliases_onet ON taxonomy_aliases (onet_code);

CREATE TABLE learner_profile_extras (
	user_id INTEGER NOT NULL, 
	kind VARCHAR(6) NOT NULL, 
	position SMALLINT NOT NULL, 
	cip_code VARCHAR(7), 
	onet_code VARCHAR(10), 
	input_text VARCHAR(255), 
	match_method VARCHAR(20), 
	created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT timezone('UTC', now()) NOT NULL, 
	PRIMARY KEY (user_id, kind, position), 
	CONSTRAINT ck_profile_extra_kind CHECK (kind IN ('field', 'career')), 
	CONSTRAINT ck_profile_extra_position CHECK (position BETWEEN 2 AND 5), 
	CONSTRAINT ck_profile_extra_code CHECK ((kind = 'field' AND cip_code IS NOT NULL AND onet_code IS NULL) OR (kind = 'career' AND onet_code IS NOT NULL AND cip_code IS NULL)), 
	CONSTRAINT uq_profile_extra_cip UNIQUE (user_id, cip_code), 
	CONSTRAINT uq_profile_extra_onet UNIQUE (user_id, onet_code), 
	FOREIGN KEY(user_id) REFERENCES learner_profiles (user_id) ON DELETE CASCADE, 
	FOREIGN KEY(cip_code) REFERENCES cip_programs (code), 
	FOREIGN KEY(onet_code) REFERENCES onet_occupations (code)
);

-- Trigger kiểm tra số chiều vector (app/db/ddl_extras.py)
CREATE OR REPLACE FUNCTION check_bm25_dim() RETURNS trigger AS $$
DECLARE v integer;
BEGIN
    IF NEW.bm25 IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT vocab_size INTO v FROM rec_model_versions WHERE is_active;
    IF v IS NOT NULL AND (NEW.bm25::text ~ ('/' || v || '$')) IS NOT TRUE THEN
        RAISE EXCEPTION 'course_chunks.bm25 không khớp vocab_size % của phiên bản đang hoạt động', v;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION bump_data_version() RETURNS trigger AS $$
BEGIN
    UPDATE data_versions SET version = version + 1, updated_at = timezone('UTC', now()) WHERE name = TG_TABLE_NAME;
    RETURN NULL;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_course_chunk_bm25_dim ON course_chunks;

CREATE TRIGGER trg_course_chunk_bm25_dim BEFORE INSERT OR UPDATE OF bm25 ON course_chunks FOR EACH ROW EXECUTE FUNCTION check_bm25_dim();

INSERT INTO data_versions (name, version) VALUES ('interactions', 0) ON CONFLICT (name) DO NOTHING;

DROP TRIGGER IF EXISTS trg_interactions_version ON interactions;

CREATE TRIGGER trg_interactions_version AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON interactions FOR EACH STATEMENT EXECUTE FUNCTION bump_data_version();
