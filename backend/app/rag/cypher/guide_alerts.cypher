MATCH (i:Incident {split:'train', source:'GUIDE', version:'guide_v1'})-[:CONTAINS]->
      (a:Alert {source:'GUIDE', version:'guide_v1'})
WHERE a.id STARTS WITH $prefix AND i.id = a.uid AND i.org_id = a.org_id
RETURN a.id AS id, i.id AS incident_id, a.org_id AS org_id,
       a.first_seen AS first_seen, a.last_seen AS last_seen, a.technique_ids AS technique_ids
ORDER BY id SKIP $offset LIMIT $limit
