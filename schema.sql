-- SQL Migrations for Job Search System
-- Tables: companies, hiring_agencies, contacts, job_postings, job_recruiter_links, source_poll_configs

CREATE TABLE IF NOT EXISTS public.companies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    domain TEXT,
    website_url TEXT,
    linkedin_url TEXT UNIQUE,
    logo_url TEXT,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.hiring_agencies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    domain TEXT,
    website_url TEXT,
    linkedin_url TEXT UNIQUE,
    logo_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.contacts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    linkedin_url TEXT UNIQUE,
    headline TEXT,
    avatar_url TEXT,
    email TEXT,
    contact_type TEXT DEFAULT 'in_house_hr', -- 'in_house_hr', 'agency_recruiter', 'external'
    company_id UUID REFERENCES public.companies(id) ON DELETE SET NULL,
    agency_id UUID REFERENCES public.hiring_agencies(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.job_postings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source TEXT NOT NULL, -- 'linkedin', 'indeed', 'wellfound'
    source_job_id TEXT NOT NULL,
    title TEXT NOT NULL,
    company_id UUID REFERENCES public.companies(id) ON DELETE SET NULL,
    agency_id UUID REFERENCES public.hiring_agencies(id) ON DELETE SET NULL,
    location TEXT,
    workplace_type TEXT, -- 'On-site', 'Hybrid', 'Remote'
    employment_type TEXT, -- 'Full-time', 'Contract', etc.
    apply_type TEXT DEFAULT 'external', -- 'easy_apply', 'external'
    apply_url TEXT NOT NULL,
    posted_time_raw TEXT,
    applicant_count TEXT,
    jrd_text TEXT,
    jrd_html TEXT,
    last_scrape_error TEXT, -- set when a (re-)scrape attempt fails; cleared on the next successful scrape
    last_scrape_error_at TIMESTAMPTZ,
    status TEXT DEFAULT 'INDEXED', -- 'INDEXED', 'SCRAPED', 'READY_FOR_APPLICATION', 'APPLIED', 'REJECTED'
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uq_source_job UNIQUE (source, source_job_id)
);

CREATE TABLE IF NOT EXISTS public.job_recruiter_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_posting_id UUID NOT NULL REFERENCES public.job_postings(id) ON DELETE CASCADE,
    contact_id UUID NOT NULL REFERENCES public.contacts(id) ON DELETE CASCADE,
    role_in_job TEXT DEFAULT 'job_poster', -- 'job_poster', 'people_to_reach_out', 'hiring_team'
    is_primary BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT uq_job_contact UNIQUE (job_posting_id, contact_id)
);

CREATE TABLE IF NOT EXISTS public.source_poll_configs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    config_id TEXT UNIQUE,
    name TEXT,
    source_name TEXT NOT NULL,
    search_url TEXT NOT NULL,
    cron_interval_minutes INT DEFAULT 120,
    max_pages INT DEFAULT 1,
    auto_enrich BOOLEAN DEFAULT TRUE,
    max_enrich_per_run INT DEFAULT 25,
    is_active BOOLEAN DEFAULT TRUE,
    last_polled_at TIMESTAMPTZ,
    last_job_id TEXT,
    cursor_offset INT DEFAULT 0,
    total_jobs_scraped INT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.source_states (
    source_name TEXT PRIMARY KEY,
    cursor_offset INT DEFAULT 0,
    last_polled_at TIMESTAMPTZ,
    total_seen_in_batch INT DEFAULT 0,
    new_jobs_in_batch INT DEFAULT 0,
    seen_job_ids JSONB DEFAULT '[]'::jsonb,
    metadata JSONB DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ==============================================================================
-- Constraints & Row Level Security (RLS) Policies
-- ==============================================================================

-- 1. Unique constraints for idempotent upserting
ALTER TABLE public.companies DROP CONSTRAINT IF EXISTS uq_companies_name;
ALTER TABLE public.companies ADD CONSTRAINT uq_companies_name UNIQUE (name);

ALTER TABLE public.hiring_agencies DROP CONSTRAINT IF EXISTS uq_agencies_name;
ALTER TABLE public.hiring_agencies ADD CONSTRAINT uq_agencies_name UNIQUE (name);

-- 2. Row Level Security (RLS)
ALTER TABLE public.companies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hiring_agencies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.contacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.job_postings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.job_recruiter_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_poll_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.source_states ENABLE ROW LEVEL SECURITY;

-- 3. Anon Access Policies (matching job_application_agent pattern)
DROP POLICY IF EXISTS "Allow anon all on companies" ON public.companies;
CREATE POLICY "Allow anon all on companies" ON public.companies
    FOR ALL TO anon USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon all on hiring_agencies" ON public.hiring_agencies;
CREATE POLICY "Allow anon all on hiring_agencies" ON public.hiring_agencies
    FOR ALL TO anon USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon all on contacts" ON public.contacts;
CREATE POLICY "Allow anon all on contacts" ON public.contacts
    FOR ALL TO anon USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon all on job_postings" ON public.job_postings;
CREATE POLICY "Allow anon all on job_postings" ON public.job_postings
    FOR ALL TO anon USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon all on job_recruiter_links" ON public.job_recruiter_links;
CREATE POLICY "Allow anon all on job_recruiter_links" ON public.job_recruiter_links
    FOR ALL TO anon USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon all on source_poll_configs" ON public.source_poll_configs;
CREATE POLICY "Allow anon all on source_poll_configs" ON public.source_poll_configs
    FOR ALL TO anon USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon all on source_states" ON public.source_states;
CREATE POLICY "Allow anon all on source_states" ON public.source_states
    FOR ALL TO anon USING (true) WITH CHECK (true);


