"""Generate a small offline client index from an audited r2modmanPlus ecosystem.json."""
import json
import sys
from pathlib import Path

source = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
rules, games = [], {}
for key, game in source["games"].items():
    for profile in game.get("r2modman") or []:
        if (profile["gameInstanceType"], profile["gameSelectionDisplayMode"],
                profile["packageLoader"]) != ("game", "visible", "bepinex"):
            continue
        routes = []
        for row in profile["installRules"]:
            if row.get("subRoutes"):
                raise ValueError("Review nested routing rules first")
            routes.append([row["route"], row["defaultFileExtensions"], row["trackingMethod"],
                           row["isDefaultLocation"]])
        if routes not in rules:
            rules.append(routes)
        game = games.setdefault(key, [profile["meta"]["displayName"], [], rules.index(routes),
                                     profile.get("relativeFileExclusions") or []])
        if game[2] != rules.index(routes):
            raise ValueError("Ambiguous game variant")
        game[1].extend(x for x in profile["exeNames"] if x not in game[1])
out = Path(__file__).resolve().parents[1] / "src/mods/r2rules.json"
def dump(obj):
    return json.dumps(obj, ensure_ascii=False)
out.write_text('{"rules":[\n' + ',\n'.join(map(dump, rules)) + '\n],"games":{\n' +
               ',\n'.join(dump(k) + ':' + dump(v) for k, v in sorted(games.items())) + '\n}}\n', encoding='utf8')
print(len(games), "games,", len(rules), "route sets")
