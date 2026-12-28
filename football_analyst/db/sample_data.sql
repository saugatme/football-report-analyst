-- Tiny made-up sample data for tests and demos. NOT real match data.

INSERT INTO teams VALUES
    ('ARG', 'Argentina', 'CONMEBOL'),
    ('FRA', 'France',    'UEFA');

INSERT INTO matches VALUES
    ('M001', DATE '2026-06-20', TIME '19:00', 'group_stage', 'A', 'Example Stadium',
     'ARG', 'FRA', 2, 1, NULL,
     'https://example.org/reports/M001.pdf', 'v1', 1, NULL);

-- Columns not listed stay NULL (missing), never 0.
INSERT INTO team_match_stats
    (match_id, team_id, opponent_team_id, goals, xg, possession_pct,
     passes_attempted, passes_completed, pass_completion_pct,
     line_breaks_completed, low_block_pct,
     source_url, report_version, page_number, phases_page_number)
VALUES
    ('M001', 'ARG', 'FRA', 2, 1.8, 55.0, 520, 470, 90.4, 95, 12.0,
     'https://example.org/reports/M001.pdf', 'v1', 3, 5),
    ('M001', 'FRA', 'ARG', 1, 0.9, 45.0, 430, 370, 86.0, 70, 21.5,
     'https://example.org/reports/M001.pdf', 'v1', 3, 5);

INSERT INTO player_match_stats
    (match_id, team_id, player_id, player_name, shirt_number, position,
     goals, passes_attempted, passes_completed, pass_completion_pct,
     line_breaks_attempted, line_breaks_completed, ball_progressions,
     source_url, report_version, page_number)
VALUES
    ('M001', 'ARG', 'ARG-10', 'Player A', 10, 'FW', 2, 60, 52, 86.7, 18, 12, 9,
     'https://example.org/reports/M001.pdf', 'v1', 8),
    ('M001', 'ARG', 'ARG-5',  'Player B',  5, 'MF', 0, 85, 80, 94.1, 25, 19, NULL,
     'https://example.org/reports/M001.pdf', 'v1', 8),
    ('M001', 'FRA', 'FRA-10', 'Player C', 10, 'FW', 1, 40, 33, 82.5, 10, 6, 7,
     'https://example.org/reports/M001.pdf', 'v1', 9);
