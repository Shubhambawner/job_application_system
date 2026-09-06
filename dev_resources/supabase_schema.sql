-- ==============================================================================
-- Supabase Schema for Autonomous Job Application System
-- ==============================================================================
-- Matches db_schema.png:
--   1. tasks (with model, engine, profile_snapshot jsonb)
--   2. task_artifacts (with S3/R2 keys and URLs)
--   3. task_queue (pull-based distributed worker queue)
-- ==============================================================================

-- 1. Tasks Table
CREATE TABLE IF NOT EXISTS public.tasks (
    id TEXT PRIMARY KEY,
    timestamp TIMESTAMPTZ DEFAULT NOW(),
    job_url TEXT NOT NULL,
    portal_family TEXT NOT NULL DEFAULT 'generic',
    mode TEXT NOT NULL DEFAULT 'test',
    status TEXT NOT NULL DEFAULT 'QUEUED',
    duration_seconds DOUBLE PRECISION DEFAULT 0,
    input_tokens BIGINT DEFAULT 0,
    output_tokens BIGINT DEFAULT 0,
    thinking_tokens BIGINT DEFAULT 0,
    cache_read_tokens BIGINT DEFAULT 0,
    total_tokens BIGINT DEFAULT 0,
    cost_usd DOUBLE PRECISION DEFAULT 0,
    summary TEXT DEFAULT '',
    profile_snapshot JSONB DEFAULT '{}'::jsonb,
    resume_url TEXT DEFAULT '',
    model TEXT DEFAULT '',
    engine TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Task Artifacts Table (with Cloudflare R2 / S3 URLs)
CREATE TABLE IF NOT EXISTS public.task_artifacts (
    id BIGSERIAL PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES public.tasks(id) ON DELETE CASCADE,
    artifact_type TEXT NOT NULL,
    file_name TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    s3_key TEXT,
    s3_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Pull-Based Job Queue Table (For distributed capacity-aware workers)
CREATE TABLE IF NOT EXISTS public.task_queue (
    id BIGSERIAL PRIMARY KEY,
    task_id TEXT UNIQUE NOT NULL,
    job_url TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'test',
    resume_url TEXT DEFAULT '',
    profile_override JSONB,
    status TEXT NOT NULL DEFAULT 'QUEUED',
    priority INT DEFAULT 0,
    claimed_by TEXT,
    claimed_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    attempts INT DEFAULT 0,
    max_attempts INT DEFAULT 3,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. Indexes for fast queue polling and pagination
CREATE INDEX IF NOT EXISTS idx_tasks_timestamp ON public.tasks(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON public.tasks(status);
CREATE INDEX IF NOT EXISTS idx_artifacts_task_id ON public.task_artifacts(task_id);
CREATE INDEX IF NOT EXISTS idx_queue_poll ON public.task_queue(status, priority DESC, created_at ASC)
    WHERE status = 'QUEUED';

-- 5. Row Level Security (RLS) policies
ALTER TABLE public.tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.task_artifacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.task_queue ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Allow anon all on tasks" ON public.tasks
    FOR ALL TO anon USING (true) WITH CHECK (true);

CREATE POLICY "Allow anon all on task_artifacts" ON public.task_artifacts
    FOR ALL TO anon USING (true) WITH CHECK (true);

CREATE POLICY "Allow anon all on task_queue" ON public.task_queue
    FOR ALL TO anon USING (true) WITH CHECK (true);


