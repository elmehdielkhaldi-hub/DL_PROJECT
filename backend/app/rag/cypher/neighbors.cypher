MATCH (:Incident {split: 'train'})-[:CONTAINS]->(a:Alert {id: $alert_id})
MATCH (a)-[:INVOLVES]->(e)<-[:INVOLVES]-(b:Alert)
WHERE (e:User OR e:IP OR e:Host)
  AND b <> a AND b.org_id = a.org_id AND e.org_id = a.org_id
  AND EXISTS { MATCH (:Incident {split: 'train'})-[:CONTAINS]->(b) }
WITH b, CASE WHEN e:User THEN 'user' WHEN e:IP THEN 'ip' ELSE 'host' END AS kind,
     count(DISTINCT e) AS shared_count, min(e.id) AS example_id
WITH b, collect({kind: kind, shared_count: shared_count, example_id: example_id}) AS links,
     sum(CASE WHEN kind IN $preferred THEN 1 ELSE 0 END) AS matches,
     sum(shared_count) AS total
RETURN b.id AS related_alert, links, matches, total
ORDER BY matches DESC, size(links) DESC, total DESC, related_alert
LIMIT $top_k
