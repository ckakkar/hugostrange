-- Render job queue (spec §2 Phase 1): rows are enqueued by the API/editor and
-- claimed by GPU workers polling with `hugostrange worker`. The scene graph is
-- embedded as jsonb so a worker needs nothing but this row to run a job.

create table if not exists render_jobs (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  status      text not null default 'queued'
              check (status in ('queued', 'running', 'done', 'failed')),
  scene       jsonb not null,
  camera_id   text,
  quality     text not null default 'draft' check (quality in ('draft', 'final')),
  claimed_by  text,
  claimed_at  timestamptz,
  finished_at timestamptz,
  output_path text,
  error       text
);

create index if not exists render_jobs_queued_idx
  on render_jobs (created_at)
  where status = 'queued';

-- Workers authenticate with the service-role key (bypasses RLS). Enabling RLS
-- with no policies keeps anon/authenticated clients out entirely; client-facing
-- enqueue/read access gets explicit policies when the Phase 2 editor lands.
alter table render_jobs enable row level security;
