-- 数据集制作 API：线上数据库结构快照（PostgreSQL 18.1，pg_dump --schema-only）。
-- 参考用。建表的唯一事实来源是 backend/src/dataset_backend/schema.py，
-- 后端启动时幂等执行；本文件不参与部署。

--
-- PostgreSQL database dump
--


-- Dumped from database version 18.1
-- Dumped by pg_dump version 18.1

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: chunk; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA chunk;


--
-- Name: file; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA file;


--
-- Name: literature; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA literature;


--
-- Name: metadata; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA metadata;


--
-- Name: project; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA project;


--
-- Name: question; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA question;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: chunk; Type: TABLE; Schema: chunk; Owner: -
--

CREATE TABLE chunk.chunk (
    id uuid NOT NULL,
    project_id uuid NOT NULL,
    literature_id uuid NOT NULL,
    source_name text NOT NULL,
    content text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT chunk_content_check CHECK ((length(btrim(content)) > 0))
);


--
-- Name: stored_object; Type: TABLE; Schema: file; Owner: -
--

CREATE TABLE file.stored_object (
    id uuid NOT NULL,
    original_name text NOT NULL,
    media_type text NOT NULL,
    size_bytes bigint NOT NULL,
    sha256 character(64) NOT NULL,
    storage_key text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT stored_object_size_bytes_check CHECK ((size_bytes >= 0))
);


--
-- Name: ga_pair; Type: TABLE; Schema: literature; Owner: -
--

CREATE TABLE literature.ga_pair (
    id uuid NOT NULL,
    project_id uuid NOT NULL,
    literature_id uuid NOT NULL,
    pair_number integer NOT NULL,
    genre_title text NOT NULL,
    genre_desc text DEFAULT ''::text NOT NULL,
    audience_title text NOT NULL,
    audience_desc text DEFAULT ''::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ga_pair_audience_title_check CHECK ((length(btrim(audience_title)) > 0)),
    CONSTRAINT ga_pair_genre_title_check CHECK ((length(btrim(genre_title)) > 0)),
    CONSTRAINT ga_pair_pair_number_check CHECK ((pair_number > 0))
);


--
-- Name: literature; Type: TABLE; Schema: literature; Owner: -
--

CREATE TABLE literature.literature (
    id uuid NOT NULL,
    name text NOT NULL,
    original_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    project_id uuid NOT NULL,
    CONSTRAINT literature_name_check CHECK ((length(btrim(name)) > 0))
);


--
-- Name: entry; Type: TABLE; Schema: metadata; Owner: -
--

CREATE TABLE metadata.entry (
    owner_type text NOT NULL,
    owner_id uuid NOT NULL,
    key text NOT NULL,
    value text NOT NULL,
    CONSTRAINT entry_owner_type_check CHECK ((owner_type = ANY (ARRAY['literature'::text, 'chunk'::text])))
);


--
-- Name: model; Type: TABLE; Schema: project; Owner: -
--

CREATE TABLE project.model (
    id uuid NOT NULL,
    project_id uuid NOT NULL,
    name text NOT NULL,
    base_url text NOT NULL,
    api_key text NOT NULL,
    model_name text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT model_api_key_check CHECK ((length(btrim(api_key)) > 0)),
    CONSTRAINT model_base_url_check CHECK ((length(btrim(base_url)) > 0)),
    CONSTRAINT model_model_name_check CHECK ((length(btrim(model_name)) > 0)),
    CONSTRAINT model_name_check CHECK ((length(btrim(name)) > 0))
);


--
-- Name: project; Type: TABLE; Schema: project; Owner: -
--

CREATE TABLE project.project (
    id uuid NOT NULL,
    name text NOT NULL,
    created_at timestamp with time zone NOT NULL,
    selected_model_id uuid,
    CONSTRAINT project_name_check CHECK ((length(btrim(name)) > 0))
);


--
-- Name: setting; Type: TABLE; Schema: project; Owner: -
--

CREATE TABLE project.setting (
    project_id uuid NOT NULL,
    key text NOT NULL,
    value text NOT NULL
);


--
-- Name: question; Type: TABLE; Schema: question; Owner: -
--

CREATE TABLE question.question (
    id uuid NOT NULL,
    project_id uuid NOT NULL,
    chunk_id uuid NOT NULL,
    text text NOT NULL,
    ga_pair_id uuid,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT question_text_check CHECK ((length(btrim(text)) > 0))
);


--
-- Name: chunk chunk_pkey; Type: CONSTRAINT; Schema: chunk; Owner: -
--

ALTER TABLE ONLY chunk.chunk
    ADD CONSTRAINT chunk_pkey PRIMARY KEY (id);


--
-- Name: stored_object stored_object_pkey; Type: CONSTRAINT; Schema: file; Owner: -
--

ALTER TABLE ONLY file.stored_object
    ADD CONSTRAINT stored_object_pkey PRIMARY KEY (id);


--
-- Name: stored_object stored_object_storage_key_key; Type: CONSTRAINT; Schema: file; Owner: -
--

ALTER TABLE ONLY file.stored_object
    ADD CONSTRAINT stored_object_storage_key_key UNIQUE (storage_key);


--
-- Name: ga_pair ga_pair_literature_id_pair_number_key; Type: CONSTRAINT; Schema: literature; Owner: -
--

ALTER TABLE ONLY literature.ga_pair
    ADD CONSTRAINT ga_pair_literature_id_pair_number_key UNIQUE (literature_id, pair_number);


--
-- Name: ga_pair ga_pair_pkey; Type: CONSTRAINT; Schema: literature; Owner: -
--

ALTER TABLE ONLY literature.ga_pair
    ADD CONSTRAINT ga_pair_pkey PRIMARY KEY (id);


--
-- Name: literature literature_original_id_key; Type: CONSTRAINT; Schema: literature; Owner: -
--

ALTER TABLE ONLY literature.literature
    ADD CONSTRAINT literature_original_id_key UNIQUE (original_id);


--
-- Name: literature literature_pkey; Type: CONSTRAINT; Schema: literature; Owner: -
--

ALTER TABLE ONLY literature.literature
    ADD CONSTRAINT literature_pkey PRIMARY KEY (id);


--
-- Name: entry entry_pkey; Type: CONSTRAINT; Schema: metadata; Owner: -
--

ALTER TABLE ONLY metadata.entry
    ADD CONSTRAINT entry_pkey PRIMARY KEY (owner_type, owner_id, key);


--
-- Name: model model_pkey; Type: CONSTRAINT; Schema: project; Owner: -
--

ALTER TABLE ONLY project.model
    ADD CONSTRAINT model_pkey PRIMARY KEY (id);


--
-- Name: project project_pkey; Type: CONSTRAINT; Schema: project; Owner: -
--

ALTER TABLE ONLY project.project
    ADD CONSTRAINT project_pkey PRIMARY KEY (id);


--
-- Name: setting setting_pkey; Type: CONSTRAINT; Schema: project; Owner: -
--

ALTER TABLE ONLY project.setting
    ADD CONSTRAINT setting_pkey PRIMARY KEY (project_id, key);


--
-- Name: question question_pkey; Type: CONSTRAINT; Schema: question; Owner: -
--

ALTER TABLE ONLY question.question
    ADD CONSTRAINT question_pkey PRIMARY KEY (id);


--
-- Name: chunk_literature_idx; Type: INDEX; Schema: chunk; Owner: -
--

CREATE INDEX chunk_literature_idx ON chunk.chunk USING btree (literature_id);


--
-- Name: ga_pair_literature_idx; Type: INDEX; Schema: literature; Owner: -
--

CREATE INDEX ga_pair_literature_idx ON literature.ga_pair USING btree (literature_id);


--
-- Name: ga_pair_project_idx; Type: INDEX; Schema: literature; Owner: -
--

CREATE INDEX ga_pair_project_idx ON literature.ga_pair USING btree (project_id);


--
-- Name: literature_project_idx; Type: INDEX; Schema: literature; Owner: -
--

CREATE INDEX literature_project_idx ON literature.literature USING btree (project_id);


--
-- Name: entry_search_idx; Type: INDEX; Schema: metadata; Owner: -
--

CREATE INDEX entry_search_idx ON metadata.entry USING btree (owner_type, key, value);


--
-- Name: project_model_project_idx; Type: INDEX; Schema: project; Owner: -
--

CREATE INDEX project_model_project_idx ON project.model USING btree (project_id);


--
-- Name: question_chunk_idx; Type: INDEX; Schema: question; Owner: -
--

CREATE INDEX question_chunk_idx ON question.question USING btree (chunk_id);


--
-- Name: question_ga_pair_idx; Type: INDEX; Schema: question; Owner: -
--

CREATE INDEX question_ga_pair_idx ON question.question USING btree (ga_pair_id);


--
-- Name: question_project_idx; Type: INDEX; Schema: question; Owner: -
--

CREATE INDEX question_project_idx ON question.question USING btree (project_id);


--
-- PostgreSQL database dump complete
--


