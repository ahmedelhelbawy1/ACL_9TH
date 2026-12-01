// Lint every Cypher template with Neo4j's official parser + semantic analyser.
//   npm install @neo4j-cypher/language-support
//   python -c "import json;from retrieval.templates import TEMPLATES;json.dump({k:t.cypher for k,t in TEMPLATES.items()},open('templates.json','w'))"
//   node tools/lint_cypher.js templates.json
const {lintCypherQuery} = require('@neo4j-cypher/language-support');
const qs = require(require('path').resolve(process.argv[2] || 'templates.json'));
const schema = {
  labels: ['Driver','Constructor','Circuit','Season','Status','Race','Result','Qualifying','PitStop'],
  relationshipTypes: ['AT_CIRCUIT','IN_SEASON','FOR_RACE','BY_DRIVER','FOR_CONSTRUCTOR','HAS_STATUS'],
  propertyKeys: ('driverId driverRef number code forename surname dob nationality constructorId constructorRef ' +
    'constructor_name constructor_nationality circuitId circuitRef circuit_name circuit_loc circuit_country lat lng alt ' +
    'year statusId status raceId round name date time resultId grid position positionText positionOrder points laps ' +
    'milliseconds fastestLap rank fastestLapTime fastestLapSpeed qualifyId q1 q2 q3 eventId stop lap duration').split(' '),
};
(async () => {
  let errors = 0;
  for (const [id, q] of Object.entries(qs)) {
    let res = lintCypherQuery(q, schema);
    if (res && typeof res.then === 'function') res = await res;
    const diags = Array.isArray(res) ? res : (res.diagnostics || []);
    for (const d of diags) {
      if (d.severity === 1) errors++;
      console.log(id, d.severity === 1 ? 'ERROR' : 'warning', d.message);
    }
  }
  console.log(`${Object.keys(qs).length} templates, ${errors} errors`);
  process.exit(errors ? 1 : 0);
})();
