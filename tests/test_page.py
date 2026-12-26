"""The page carries its own copy of the additions check. It must say the same thing as the program."""

import copy
import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from samples import EN, report

from mizania.analyse import read
from mizania.check.sums import add_up, decimals
from mizania.documents.pages import Document

SITE = Path(__file__).parents[1] / "src" / "mizania" / "site" / "template.html"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_page_and_the_program_agree(tmp_path):
    rng, cases = random.Random(3), []
    tables = read(Document(report(EN)), 2023).tables
    for name, table in tables.items():
        for _ in range(150):
            changed = copy.deepcopy(table)
            row = rng.choice(changed.rows)
            row.cells[2023].value = rng.choice([row.cells[2023].value, rng.choice(changed.rows).cells[2023].value, float(rng.randrange(-900, 1700))])
            rows = [{"l": r.label, "s": r.section, "k": r.key, "d": decimals(r), "v": r.cells[2023].value} for r in changed.rows]
            free = name == "income"
            cases.append({"rows": rows, "free": free, "want": sorted(add_up(changed, 2023, signs_are_free=free))})
    source = SITE.read_text()
    engine = source[source.index("const TOTAL="):source.index("const RULES=")]
    detail = re.search(r"fold", engine)
    assert detail is None                                            # the page leaves out the 'of which' lines: none in the reports it shows
    script = f"""{engine}
const C={json.dumps(cases)};let bad=0;
for(const c of C){{const got=Object.keys(addUp(c.rows,i=>c.rows[i].v,c.free)).map(Number).sort((a,b)=>a-b);
if(JSON.stringify(got)!==JSON.stringify(c.want))bad++}}
console.log(bad)"""
    file = tmp_path / "check.js"
    file.write_text(script)
    assert subprocess.run(["node", str(file)], capture_output=True, text=True, timeout=60).stdout.strip() == "0"
