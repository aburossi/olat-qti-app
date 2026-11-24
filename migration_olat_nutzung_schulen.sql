-- Migration olat_nutzung_schulen_abrechnung (bbw-hko-Supabase, Projekt mbslkjxkleiudzsbjqau)
-- Einspielen: Supabase-Dashboard → SQL Editor, einmal ausführen. Additiv; die alte Funktion olat_nutzung bleibt.

-- Welcher OpenAI-Schlüssel hat die Umwandlung bezahlt (bbw/BMS); ältere Zeilen bleiben NULL.
alter table public.olat_umwandlungen add column if not exists abrechnung text;

-- Gesamtsicht je Person, Domain und Schlüssel; nur kt1/reviewer.
create or replace function public.olat_nutzung_schulen(tage integer default 365)
returns table(domain text, nutzer text, abrechnung text, umwandlungen bigint, pdf bigint, yaml bigint,
              eingabe bigint, ausgabe bigint, kosten_usd numeric, letzte timestamptz)
language plpgsql security definer set search_path to 'public'
as $function$
begin
  if not exists (select 1 from public.profiles p where p.id = auth.uid() and p.role in ('kt1', 'reviewer')) then
    raise exception 'Nur kt1 und reviewer dürfen die Gesamtnutzung sehen';
  end if;
  return query
    select lower(split_part(u.email, '@', 2))::text,
           coalesce(p.full_name, u.email)::text,
           o.abrechnung::text,
           count(*)::bigint,
           count(*) filter (where o.quelle = 'pdf')::bigint,
           count(*) filter (where o.quelle = 'yaml')::bigint,
           coalesce(sum(o.eingabe_tokens), 0)::bigint,
           coalesce(sum(o.ausgabe_tokens), 0)::bigint,
           coalesce(sum(o.kosten_usd), 0),
           max(o.erstellt)
    from public.olat_umwandlungen o
    join auth.users u on u.id = o.user_id
    left join public.profiles p on p.id = o.user_id
    where o.erstellt > now() - make_interval(days => tage)
    group by 1, 2, 3
    order by 1, 9 desc;
end;
$function$;

revoke all on function public.olat_nutzung_schulen(integer) from public, anon;
grant execute on function public.olat_nutzung_schulen(integer) to authenticated;
