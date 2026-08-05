```
SELECT e.id, x.key, x.value ->> '$.line' line FROM events e JOIN JSON_EACH(e.data -> '$.entries') x WHERE x.value ->> '$.type' = 'error';

SELECT e.id, x.key FROM events e JOIN JSON_EACH(e.data -> '$.entries') x WHERE x.value ->> '$.event.name' = "Arcane Blow" LIMIT 50;

SELECT x.value FROM events e JOIN JSON_EACH(e.data -> '$.entries') x WHERE e.id = 'b126dbb22b964e6886d856c3177c1fe8' AND (key >= 2492 AND key <= 2512);

WITH filtered AS (
  SELECT e.id, x.key
  FROM events e
  JOIN JSON_EACH(e.data -> '$.entries') x
  WHERE x.value ->> '$.event.event_type' = 'SPARK_FAIL'
  LIMIT 1
)
SELECT e.id, x.key, x.value AS v
FROM events e
JOIN filtered ON e.id = filtered.id
JOIN JSON_EACH(e.data -> '$.entries') x
WHERE x.key BETWEEN filtered.key - 10 AND filtered.key + 10;

sqlite3 data/db.sqlite "SELECT DISTINCT d.data ->> '$.meta.battleType.id' bt, e.data ->> '$.entries[0].event.max' FROM battle_logs_details_summary d INNER JOIN battle_logs_events e ON d.id = e.id ORDER BY bt"

Grindfest|1000
arena challenge #105|1
arena challenge #106|1
arena challenge #107|1
arena challenge #108|1
arena challenge #109|1
arena challenge #110|1
arena challenge #111|1
arena challenge #112|1
arena challenge #16|30
arena challenge #17|35
arena challenge #19|40
arena challenge #20|45
arena challenge #21|50
arena challenge #23|55
arena challenge #24|60
arena challenge #26|65
arena challenge #26|
arena challenge #27|70
arena challenge #28|75
arena challenge #29|80
arena challenge #32|85
arena challenge #33|90
arena challenge #34|95
arena challenge #35|100
random encounter|

"33": "Arena - DwD",
"34": "Arena - PGC",
"35": "Arena - SPL",
"105": "RoB - Konata",
"106": "RoB - Asahina",
"107": "RoB - Asakura",
"108": "RoB - Nagato",
"109": "RoB - Real Life",
"110": "RoB - Unicorn",
"111": "RoB - FSM",
"112": "RoB - TTT",
```

rclone copy ./data/bl.sqlite ./data/bak/
rclone copy ./data/bl.sqlite-shm ./data/bak/
rclone copy ./data/bl.sqlite-wal ./data/bak/
rclone copy ./data/cache ./data/bak/
rclone copy ./data/db.sqlite ./data/bak/
rclone copy ./data/db.sqlite-shm ./data/bak/
rclone copy ./data/db.sqlite-wal ./data/bak/
