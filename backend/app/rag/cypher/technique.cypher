MATCH (:Incident {split: 'train'})-[:CONTAINS]->(a:Alert {id: $alert_id})
MATCH (a)-[:USES]->(t:Technique)
OPTIONAL MATCH (t)-[:PART_OF]->(ta:Tactic)
RETURN DISTINCT t.id AS technique_id, t.name AS technique,
       ta.id AS tactic_id, ta.name AS tactic
ORDER BY technique_id, tactic_id
LIMIT $top_k
