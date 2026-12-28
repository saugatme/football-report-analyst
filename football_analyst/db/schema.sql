-- Football Report Analyst: DuckDB schema
--
-- The stat columns match the JSON extracted from the FIFA World Cup 2026
-- post-match reports (data/processed/*_extraction.json in the team repo) and
-- use the same metric names. db/load_reports.py fills these tables.
--
-- Conventions
--   * Wide format: one row per match (matches), per team (teams),
--     per team per match (team_match_stats), per player per match
--     (player_match_stats). One column per metric.
--   * IDs are the same in every report:
--       team_id   = FIFA 3-letter code, e.g. 'ARG'
--       match_id  = FIFA match number as text, e.g. 'M009'
--       player_id = team_id || '-' || shirt number, e.g. 'ARG-10'
--         (squad numbers are fixed for the whole tournament)
--   * Missing values are NULL, never 0. No column has a DEFAULT.
--   * Units are in the column name:
--       _pct = percentage from 0 to 100     _m = metres
--       _kmh = kilometres per hour          no suffix = a count
--   * Every stats row keeps where it came from:
--       source_url, report_version, page_number.
--     Statistics from another PDF page have their own *_page_number.
--   * Column comments (COMMENT ON COLUMN) hold the metric definitions.
--     The schema ranker can read them with:
--       SELECT table_name, column_name, data_type, comment
--       FROM duckdb_columns() WHERE NOT internal;


CREATE TABLE teams (
    team_id       VARCHAR PRIMARY KEY,   -- 'ARG'
    team_name     VARCHAR NOT NULL,      -- 'Argentina'
    confederation VARCHAR                -- 'CONMEBOL'
);


CREATE TABLE matches (
    match_id        VARCHAR PRIMARY KEY, -- 'M009'
    match_date      DATE,
    kickoff_local_time TIME,
    stage           VARCHAR,             -- 'group_stage'
    group_name      VARCHAR,             -- 'A'..'L', NULL in knockout rounds
    venue           VARCHAR,
    home_team_id    VARCHAR NOT NULL,    -- team printed first in the report
    away_team_id    VARCHAR NOT NULL,
    home_score      INTEGER,
    away_score      INTEGER,
    possession_in_contest_pct DOUBLE,
    -- provenance
    source_url      VARCHAR NOT NULL,
    report_version  VARCHAR NOT NULL,
    page_number     INTEGER NOT NULL,             -- cover page
    possession_in_contest_page_number INTEGER
);


-- One row per team per match.
-- Holds two families of the report: team summary statistics and
-- team phases of play. They are on different pages, so phases of play
-- has its own page column (phases_page_number).
CREATE TABLE team_match_stats (
    match_id              VARCHAR NOT NULL,
    team_id               VARCHAR NOT NULL,
    opponent_team_id      VARCHAR NOT NULL,

    -- team summary statistics
    goals                 INTEGER,
    xg                    DOUBLE,
    attempts_at_goal      INTEGER,
    attempts_on_target    INTEGER,
    possession_pct        DOUBLE,
    passes_attempted      INTEGER,
    passes_completed      INTEGER,
    pass_completion_pct   DOUBLE,
    line_breaks_completed INTEGER,
    defensive_line_breaks INTEGER,
    receptions_in_final_third INTEGER,
    crosses               INTEGER,
    ball_progressions     INTEGER,
    defensive_pressures_total  INTEGER,
    defensive_pressures_direct INTEGER,
    forced_turnovers      INTEGER,
    second_balls          INTEGER,
    total_distance_m      DOUBLE,
    zone_4_distance_m     DOUBLE,

    -- team phases of play
    -- in possession
    build_up_unopposed_pct  DOUBLE,
    build_up_opposed_pct    DOUBLE,
    progression_pct         DOUBLE,
    final_third_pct         DOUBLE,
    long_ball_pct           DOUBLE,
    attacking_transition_pct DOUBLE,
    counter_attack_pct      DOUBLE,
    set_piece_pct           DOUBLE,
    -- out of possession
    high_press_pct          DOUBLE,
    mid_press_pct           DOUBLE,
    low_press_pct           DOUBLE,
    high_block_pct          DOUBLE,
    mid_block_pct           DOUBLE,
    low_block_pct           DOUBLE,
    recovery_pct            DOUBLE,
    defensive_transition_pct DOUBLE,
    counter_press_pct       DOUBLE,

    -- provenance
    source_url            VARCHAR NOT NULL,
    report_version        VARCHAR NOT NULL,
    page_number           INTEGER NOT NULL,  -- page of the summary statistics
    phases_page_number    INTEGER,           -- page of the phases of play

    PRIMARY KEY (match_id, team_id)
);


-- One row per player per match, only for players who took part.
-- Substitutes who stayed on the bench have no statistics and no row.
CREATE TABLE player_match_stats (
    match_id              VARCHAR NOT NULL,
    team_id               VARCHAR NOT NULL,
    player_id             VARCHAR NOT NULL,  -- 'GER-7'
    player_name           VARCHAR NOT NULL,
    shirt_number          INTEGER,
    position              VARCHAR,           -- 'GK', 'DF', 'MF', 'FW'
    lineup_status         VARCHAR,           -- 'starter' or 'bench'

    -- distribution and attacking (page_number)
    goals                 INTEGER,
    attempts_at_goal      INTEGER,
    passes_attempted      INTEGER,
    passes_completed      INTEGER,
    pass_completion_pct   DOUBLE,
    line_breaks_attempted INTEGER,
    line_breaks_completed INTEGER,
    line_break_completion_pct DOUBLE,
    ball_progressions     INTEGER,
    switches_of_play      INTEGER,
    crosses_attempted     INTEGER,
    crosses_completed     INTEGER,
    take_ons              INTEGER,
    step_ins              INTEGER,

    -- offers to receive the ball (offers_page_number)
    total_offers          INTEGER,
    offers_received       INTEGER,
    offers_in_front       INTEGER,
    offers_in_between     INTEGER,
    offers_out_to_in      INTEGER,
    offers_in_to_out      INTEGER,
    offers_in_behind      INTEGER,
    offers_no_movement    INTEGER,

    -- defending (defensive_page_number)
    tackles_made          INTEGER,
    tackles_won           INTEGER,
    blocks                INTEGER,
    interceptions         INTEGER,
    pressing_direct       INTEGER,
    pressing_indirect     INTEGER,
    duels_won_aerial      INTEGER,
    duels_won_physical    INTEGER,
    possession_contests_won INTEGER,
    clearances            INTEGER,
    loose_ball_receptions INTEGER,
    pushing_on            INTEGER,
    pushing_on_into_pressing INTEGER,
    possession_regains    INTEGER,
    possession_interrupted INTEGER,

    -- physical (physical_page_number)
    total_distance_m      DOUBLE,
    zone_1_distance_m     DOUBLE,
    zone_2_distance_m     DOUBLE,
    zone_3_distance_m     DOUBLE,
    zone_4_distance_m     DOUBLE,
    zone_5_distance_m     DOUBLE,
    high_speed_runs       INTEGER,
    sprints               INTEGER,
    top_speed_kmh         DOUBLE,

    -- provenance
    source_url            VARCHAR NOT NULL,
    report_version        VARCHAR NOT NULL,
    page_number           INTEGER NOT NULL,  -- page of the distribution statistics
    lineup_page_number    INTEGER,
    offers_page_number    INTEGER,
    defensive_page_number INTEGER,
    physical_page_number  INTEGER,

    PRIMARY KEY (match_id, player_id)
);


-- Metric definitions (read by the schema ranker and shown to the LLM)
COMMENT ON TABLE teams IS 'One row per national team. team_id is the FIFA 3-letter code.';
COMMENT ON TABLE matches IS 'One row per match: date, stage, teams and final score.';
COMMENT ON TABLE team_match_stats IS 'One row per team per match: team summary statistics and phases of play. The phase percentages of a team do not add up to 100.';
COMMENT ON TABLE player_match_stats IS 'One row per player per match: distribution, offers, defensive and physical statistics. Only players who took part have a row.';


COMMENT ON COLUMN teams.team_name IS 'Name as printed in the reports, e.g. Germany, Ecuador, Curaçao, Côte d''Ivoire (Ivory Coast).';
COMMENT ON COLUMN matches.home_team_id IS 'Team printed first in the report. Not a real home advantage.';
COMMENT ON COLUMN matches.home_score IS 'Final score of the team printed first in the report.';
COMMENT ON COLUMN matches.stage IS 'Stage as written by the extraction, e.g. group_stage.';
COMMENT ON COLUMN matches.possession_in_contest_pct IS 'Percent of the match when neither team controlled the ball. The two possession_pct values plus this one add up to 100.';

COMMENT ON COLUMN team_match_stats.goals IS 'Goals scored by the team.';
COMMENT ON COLUMN team_match_stats.xg IS 'Expected goals: sum of the chance that each attempt becomes a goal.';
COMMENT ON COLUMN team_match_stats.possession_pct IS 'Share of ball possession, percent 0-100.';
COMMENT ON COLUMN team_match_stats.pass_completion_pct IS 'passes_completed / passes_attempted, percent 0-100.';
COMMENT ON COLUMN team_match_stats.line_breaks_completed IS 'Line-break passes that reached a teammate.';
COMMENT ON COLUMN team_match_stats.forced_turnovers IS 'Times the team won the ball back by pressure, tackle or interception.';
COMMENT ON COLUMN team_match_stats.build_up_unopposed_pct IS 'In possession: percent of time building up from the back without pressure.';
COMMENT ON COLUMN team_match_stats.build_up_opposed_pct IS 'In possession: percent of time building up from the back under pressure.';
COMMENT ON COLUMN team_match_stats.progression_pct IS 'In possession: percent of time moving the ball through midfield.';
COMMENT ON COLUMN team_match_stats.final_third_pct IS 'In possession: percent of time with the ball in the final third.';
COMMENT ON COLUMN team_match_stats.long_ball_pct IS 'In possession: percent of time in long-ball play.';
COMMENT ON COLUMN team_match_stats.attacking_transition_pct IS 'In possession: percent of time in transition right after winning the ball.';
COMMENT ON COLUMN team_match_stats.counter_attack_pct IS 'In possession: percent of time in counter-attacks.';
COMMENT ON COLUMN team_match_stats.set_piece_pct IS 'In possession: percent of time in set pieces.';
COMMENT ON COLUMN team_match_stats.high_press_pct IS 'Out of possession: percent of time pressing high up the pitch.';
COMMENT ON COLUMN team_match_stats.mid_press_pct IS 'Out of possession: percent of time pressing in midfield.';
COMMENT ON COLUMN team_match_stats.low_press_pct IS 'Out of possession: percent of time pressing in their own half.';
COMMENT ON COLUMN team_match_stats.high_block_pct IS 'Out of possession: percent of time in a high defensive block.';
COMMENT ON COLUMN team_match_stats.mid_block_pct IS 'Out of possession: percent of time in a mid defensive block.';
COMMENT ON COLUMN team_match_stats.low_block_pct IS 'Out of possession: percent of time in a low (deep) defensive block.';
COMMENT ON COLUMN team_match_stats.recovery_pct IS 'Out of possession: percent of time recovering shape behind the ball.';
COMMENT ON COLUMN team_match_stats.defensive_transition_pct IS 'Out of possession: percent of time in transition right after losing the ball.';
COMMENT ON COLUMN team_match_stats.counter_press_pct IS 'Out of possession: percent of time counter-pressing right after losing the ball.';
COMMENT ON COLUMN team_match_stats.attempts_at_goal IS 'All attempts at goal (shots), on or off target.';
COMMENT ON COLUMN team_match_stats.crosses IS 'Crosses by the team. The team page does not say how many were completed.';
COMMENT ON COLUMN team_match_stats.defensive_pressures_total IS 'All defensive pressures applied, direct pressures included.';
COMMENT ON COLUMN team_match_stats.total_distance_m IS 'Total distance run by the team, in metres (printed in km with one decimal).';
COMMENT ON COLUMN team_match_stats.zone_4_distance_m IS 'Distance run at 20-25 km/h by the team, in metres (printed in km with one decimal).';
COMMENT ON COLUMN team_match_stats.phases_page_number IS 'PDF page of the phases of play table (page_number is the summary page).';

COMMENT ON COLUMN player_match_stats.player_id IS 'team_id || ''-'' || shirt_number, e.g. GER-7. Same in every report.';
COMMENT ON COLUMN player_match_stats.pass_completion_pct IS 'passes_completed / passes_attempted, percent 0-100.';
COMMENT ON COLUMN player_match_stats.line_breaks_attempted IS 'Passes attempted that go through, around or over an opposition line.';
COMMENT ON COLUMN player_match_stats.line_breaks_completed IS 'Line-break passes that reached a teammate.';
COMMENT ON COLUMN player_match_stats.ball_progressions IS 'Times the player carried the ball forward into a more dangerous area.';
COMMENT ON COLUMN player_match_stats.switches_of_play IS 'Long passes that move the ball from one side of the pitch to the other.';
COMMENT ON COLUMN player_match_stats.lineup_status IS 'starter, or bench for a substitute who came on.';
COMMENT ON COLUMN player_match_stats.goals IS 'Goals scored by the player in this match.';
COMMENT ON COLUMN player_match_stats.attempts_at_goal IS 'All attempts at goal (shots) by the player.';
COMMENT ON COLUMN player_match_stats.line_break_completion_pct IS 'line_breaks_completed / line_breaks_attempted, percent 0-100.';
COMMENT ON COLUMN player_match_stats.total_offers IS 'Times the player offered to receive the ball.';
COMMENT ON COLUMN player_match_stats.offers_received IS 'Offers after which the player received the ball.';
COMMENT ON COLUMN player_match_stats.total_distance_m IS 'Total distance run, in metres.';
COMMENT ON COLUMN player_match_stats.zone_1_distance_m IS 'Distance run at 0-7 km/h, in metres.';
COMMENT ON COLUMN player_match_stats.zone_2_distance_m IS 'Distance run at 7-15 km/h, in metres.';
COMMENT ON COLUMN player_match_stats.zone_3_distance_m IS 'Distance run at 15-20 km/h, in metres.';
COMMENT ON COLUMN player_match_stats.zone_4_distance_m IS 'Distance run at 20-25 km/h, in metres.';
COMMENT ON COLUMN player_match_stats.zone_5_distance_m IS 'Distance run at more than 25 km/h, in metres.';
COMMENT ON COLUMN player_match_stats.top_speed_kmh IS 'Highest speed reached, in km/h.';
