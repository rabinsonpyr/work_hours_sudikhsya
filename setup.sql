-- Run once in Supabase: SQL Editor -> New query -> paste -> Run
create table if not exists public.work_hours (
  work_date date primary key default current_date,
  hours     numeric(4,2) not null check (hours between 0 and 24),
  day       varchar(15) generated always as (
              case extract(isodow from work_date)
                when 1 then 'Monday'    when 2 then 'Tuesday'
                when 3 then 'Wednesday' when 4 then 'Thursday'
                when 5 then 'Friday'    when 6 then 'Saturday'
                else 'Sunday' end
            ) stored
);

-- The Streamlit app connects server-side as the database owner.
-- With RLS on and no policies, nobody can reach the table through the public API.
alter table public.work_hours enable row level security;
drop policy if exists "Logged-in users can add hours"  on public.work_hours;
drop policy if exists "Logged-in users can view hours" on public.work_hours;
revoke all on public.work_hours from anon, authenticated;
