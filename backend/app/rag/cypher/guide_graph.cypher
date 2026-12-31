MATCH (i:Incident {split:'train', source:'GUIDE', version:'guide_v1'})-[parent:CONTAINS]->
      (a:Alert {id:$alert_id, source:'GUIDE', version:'guide_v1'})
WHERE i.id = a.uid AND i.org_id = a.org_id
CALL (a, parent) {
    WITH parent
    RETURN parent AS rel, 0 AS priority, 0 AS shared
    UNION ALL
    WITH a
    MATCH (a)-[r:USES]->(t:Technique)
    RETURN r AS rel, 1 AS priority, 0 AS shared
    UNION ALL
    WITH a
    MATCH (a)-[r:INVOLVES]->(e:User|IP|Host)
    WHERE e.org_id = a.org_id AND e.source = 'GUIDE' AND e.version = 'guide_v1'
    WITH r, e ORDER BY e.id, labels(e)[0] LIMIT $budget
    RETURN r AS rel, 2 AS priority, 0 AS shared
    UNION ALL
    WITH a
    MATCH (a)-[:USES]->(t:Technique)-[r:PART_OF]->(:Tactic)
    RETURN r AS rel, 3 AS priority, 0 AS shared
    UNION ALL
    WITH a
    MATCH (a)-[:USES]->(t:Technique)<-[r:MITIGATES]-(:Mitigation)
    RETURN r AS rel, 4 AS priority, 0 AS shared
    UNION ALL
    WITH a
    MATCH (a)-[:INVOLVES]->(e:User|IP|Host)
    WHERE e.org_id = a.org_id AND e.source = 'GUIDE' AND e.version = 'guide_v1'
    WITH a, e ORDER BY e.id, labels(e)[0] LIMIT $budget
    MATCH (e)<-[r:INVOLVES]-(b:Alert {source:'GUIDE', version:'guide_v1'})
          <-[:CONTAINS]-(j:Incident {split:'train', source:'GUIDE', version:'guide_v1'})
    WHERE b <> a AND b.org_id = a.org_id AND j.org_id = a.org_id AND j.id = b.uid
    WITH b, collect(DISTINCT r) AS links
    ORDER BY size(links) DESC, b.id LIMIT $budget
    UNWIND links AS link
    RETURN link AS rel, 5 AS priority, size(links) AS shared
}
WITH priority, shared, type(rel) AS kind, startNode(rel) AS s, endNode(rel) AS d
RETURN {id:labels(s)[0]+':'+s.id, kind:labels(s)[0], label:coalesce(s.name,s.id)} AS src,
       {id:labels(d)[0]+':'+d.id, kind:labels(d)[0], label:coalesce(d.name,d.id)} AS dst,
       kind, priority
ORDER BY priority, shared DESC, src.id, dst.id
