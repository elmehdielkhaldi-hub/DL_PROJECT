MATCH (:Incident {split: 'train'})-[:CONTAINS]->(a:Alert {id: $alert_id})
MATCH (a)-[:USES]->(t:Technique)<-[:MITIGATES]-(m:Mitigation)
RETURN DISTINCT t.id AS technique_id, t.name AS technique,
       m.id AS mitigation_id, m.name AS mitigation
ORDER BY technique_id, mitigation_id
LIMIT $top_k
