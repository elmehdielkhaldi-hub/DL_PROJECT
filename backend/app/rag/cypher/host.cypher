MATCH (:Incident {split: 'train'})-[:CONTAINS]->(a:Alert {id: $alert_id})
MATCH (a)-[:INVOLVES]->(e:Host)<-[:INVOLVES]-(b:Alert)
WHERE b <> a AND b.org_id = a.org_id AND e.org_id = a.org_id
  AND EXISTS { MATCH (:Incident {split: 'train'})-[:CONTAINS]->(b) }
WITH b, count(DISTINCT e) AS shared_count, min(e.id) AS example_id
RETURN b.id AS related_alert, b.uid AS incident, example_id, shared_count
ORDER BY shared_count DESC, related_alert
LIMIT $top_k
