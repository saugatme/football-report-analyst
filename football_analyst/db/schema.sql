-- Football Report Analyst: DuckDB schema (PROVISIONAL)
--
-- The stat columns below are a first guess at what the FIFA World Cup 2026
-- post-match reports contain. Check them against real PDFs and adjust.
--
-- Conventions
--   * Wide format: one row per match (matches), per team (teams),
--     per team per match (team_match_stats), per player per match
--     (player_match_stats). One column per metric.
--   * IDs are the same in every report:
--       team_id   = FIFA 3-letter code, e.g. 'ARG'
--       match_id  = FIFA match number as text, e.g. 'M001'
--       player_id = team_id || '-' || shirt number, e.g. 'ARG-10'
--         (squad numbers are fixed for the whole tournament)
--   * Missing values are NULL, never 0. No column has a DEFAULT.
--   * Units are in the column name:
--       _pct = percentage from 0 to 100     _km = kilometres
--       _min = minutes                      no suffix = a count
--   * Every stats row keeps where it came from:
--       source_url, report_version, page_number.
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
    match_id        VARCHAR PRIMARY KEY, -- 'M001'
    match_date      DATE,
    stage           VARCHAR,             -- 'Group stage', 'Round of 32', ... 'Final'
    group_name      VARCHAR,             -- 'A'..'L', NULL in knockout rounds
    venue           VARCHAR,
    city            VARCHAR,
    home_team_id    VARCHAR NOT NULL,
    away_team_id    VARCHAR NOT NULL,
    home_score      INTEGER,             -- goals after extra time, without penalties
    away_score      INTEGER,
    home_penalties  INTEGER,             -- NULL if there was no shoot-out
    away_penalties  INTEGER,
    attendance      INTEGER,
    -- provenance
    source_url      VARCHAR NOT NULL,
    report_version  VARCHAR NOT NULL,
    page_number     INTEGER NOT NULL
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
    total_attempts        INTEGER,
    attempts_on_target    INTEGER,
    possession_pct        DOUBLE,
    passes_attempted      INTEGER,
    passes_completed      INTEGER,
    pass_completion_pct   DOUBLE,
    line_breaks_attempted INTEGER,
    line_breaks_completed INTEGER,
    crosses_attempted     INTEGER,
    crosses_completed     INTEGER,
    corners               INTEGER,
    offsides              INTEGER,
    fouls_committed       INTEGER,
    yellow_cards          INTEGER,
    red_cards             INTEGER,
    forced_turnovers      INTEGER,
    distance_covered_km   DOUBLE,

    -- team phases of play (share of match time in each phase)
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


-- One row per player per match: player distribution statistics.
CREATE TABLE player_match_stats (
    match_id              VARCHAR NOT NULL,
    team_id               VARCHAR NOT NULL,
    player_id             VARCHAR NOT NULL,  -- 'ARG-10'
    player_name           VARCHAR NOT NULL,
    shirt_number          INTEGER,
    position              VARCHAR,           -- 'GK', 'DF', 'MF', 'FW'
    minutes_played_min    INTEGER,

    passes_attempted      INTEGER,
    passes_completed      INTEGER,
    pass_completion_pct   DOUBLE,
    line_breaks_attempted INTEGER,
    line_breaks_completed INTEGER,
    ball_progressions     INTEGER,
    switches_of_play      INTEGER,
    crosses_attempted     INTEGER,
    crosses_completed     INTEGER,
    receptions_between_lines INTEGER,

    -- provenance
    source_url            VARCHAR NOT NULL,
    report_version        VARCHAR NOT NULL,
    page_number           INTEGER NOT NULL,

    PRIMARY KEY (match_id, player_id)
);


-- Metric definitions (read by the schema ranker and shown to the LLM)
COMMENT ON TABLE teams IS 'One row per national team. team_id is the FIFA 3-letter code.';
COMMENT ON TABLE matches IS 'One row per match: date, stage, teams and final score.';
COMMENT ON TABLE team_match_stats IS 'One row per team per match: team summary statistics and phases of play.';
COMMENT ON TABLE player_match_stats IS 'One row per player per match: player distribution statistics.';

COMMENT ON COLUMN matches.home_score IS 'Goals scored by the home team, including extra time, excluding penalty shoot-out.';
COMMENT ON COLUMN matches.home_penalties IS 'Penalty shoot-out goals of the home team. NULL if no shoot-out.';

COMMENT ON COLUMN team_match_stats.xg IS 'Expected goals: sum of the chance that each attempt becomes a goal.';
COMMENT ON COLUMN team_match_stats.possession_pct IS 'Share of ball possession, percent 0-100.';
COMMENT ON COLUMN team_match_stats.pass_completion_pct IS 'passes_completed / passes_attempted, percent 0-100.';
COMMENT ON COLUMN team_match_stats.line_breaks_attempted IS 'Passes attempted that go through, around or over an opposition line.';
COMMENT ON COLUMN team_match_stats.line_breaks_completed IS 'Line-break passes that reached a teammate.';
COMMENT ON COLUMN team_match_stats.forced_turnovers IS 'Times the team won the ball back by pressure, tackle or interception.';
COMMENT ON COLUMN team_match_stats.distance_covered_km IS 'Total distance run by all players of the team, in kilometres.';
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
COMMENT ON COLUMN team_match_stats.phases_page_number IS 'PDF page of the phases of play table (page_number is the summary page).';

COMMENT ON COLUMN player_match_stats.player_id IS 'team_id || ''-'' || shirt_number, e.g. ARG-10. Same in every report.';
COMMENT ON COLUMN player_match_stats.minutes_played_min IS 'Minutes on the pitch.';
COMMENT ON COLUMN player_match_stats.pass_completion_pct IS 'passes_completed / passes_attempted, percent 0-100.';
COMMENT ON COLUMN player_match_stats.line_breaks_attempted IS 'Passes attempted that go through, around or over an opposition line.';
COMMENT ON COLUMN player_match_stats.line_breaks_completed IS 'Line-break passes that reached a teammate.';
COMMENT ON COLUMN player_match_stats.ball_progressions IS 'Times the player carried the ball forward into a more dangerous area.';
COMMENT ON COLUMN player_match_stats.switches_of_play IS 'Long passes that move the ball from one side of the pitch to the other.';
COMMENT ON COLUMN player_match_stats.receptions_between_lines IS 'Times the player received the ball between the opposition midfield and defensive lines.';
