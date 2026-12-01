"""Compile an edition's dashboard cards into the dashboard's data files.

Outputs: tree.json, companies.json, products.json, gaps.json, changes.json, meta.json and report.json
(the validation report), plus state.json, the compact summary the next compile diffs against.
Reviewed mapping cards (confirmed or overridden) win over computed matches unless the product card is
newer than the review, in which case the match is recomputed and proposed for review again.
"""

import datetime

from kd_cards import issue, text
from kd_matching import mapping_key

FORMAT = "kd.dashboard/v1"
RANK = {"full": 2, "partial": 1, "none": 0}
STATUS_RANK = {"confirmed": 4, "overridden": 4, "model": 2, "precheck": 1}
DEFAULT_STALE_DAYS = 365


def _date(value):
    try:
        return datetime.date.fromisoformat(value[:10])
    except (TypeError, ValueError):
        return None


def _name(card):
    return card.get("name") if card else None


def _sort_name(card):
    return text(card.get("name")).lower()


class Compiler:
    def __init__(self, cards, matches, dictionary, skills, edition, previous_state=None, as_of=None,
                 stale_after_days=DEFAULT_STALE_DAYS, skill_problems=(), model_stats=None):
        self.cards = cards
        self.matches = {match["key"]: match for match in matches}
        self.dictionary = dictionary
        self.skills = skills
        self.edition = edition or {}
        self.previous = previous_state
        self.as_of = as_of or datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
        self.stale_after_days = stale_after_days
        self.issues = list(cards.issues)
        self.issues.extend(issue("error", "skill", "matching-skills", problem) for problem in skill_problems)
        self.model_stats = model_stats or {}

    # ---- validation ---------------------------------------------------------------------------

    def _check_references(self):
        nodes, companies = self.cards["architecture-node"], self.cards["company"]
        technologies, requirements = self.cards["technology"], self.cards["requirement"]
        products = self.cards["product"]
        for node in nodes.values():
            parent = node.get("parent")
            if parent and parent not in nodes:
                self.issues.append(issue("error", "missing-reference", node["id"], f"parent {parent} does not exist"))
        for relation in list(self.cards["relation"].values()):
            for field, group in (("company", companies), ("node", nodes)):
                if relation[field] not in group:
                    self.issues.append(issue("error", "missing-reference", relation["id"],
                                             f"{field} {relation[field]} does not exist"))
                    self.cards["relation"].pop(relation["id"], None)
                    break
        for technology in technologies.values():
            missing = [node for node in technology["nodes"] if node not in nodes]
            for node in missing:
                self.issues.append(issue("warning", "missing-reference", technology["id"], f"node {node} does not exist"))
            technology["nodes"] = [node for node in technology["nodes"] if node in nodes]
        for requirement in list(requirements.values()):
            if requirement["technology"] not in technologies:
                self.issues.append(issue("error", "missing-reference", requirement["id"],
                                         f"technology {requirement['technology']} does not exist"))
        for product in products.values():
            for base in product.get("baseProducts", []):
                if base not in products:
                    self.issues.append(issue("warning", "missing-reference", product["id"], f"base product {base} does not exist"))
            if product["productLine"] not in self.skills:
                self.issues.append(issue("warning", "unknown-product-line", product["id"],
                                         f"no matching Skill for product line {product['productLine']}"))
        for mapping in list(self.cards["mapping"].values()):
            for field, group in (("requirement", requirements), ("product", products)):
                if mapping[field] not in group:
                    self.issues.append(issue("error", "missing-reference", mapping["id"],
                                             f"{field} {mapping[field]} does not exist"))
                    self.cards["mapping"].pop(mapping["id"], None)
                    break

    def _check_tree(self):
        nodes = self.cards["architecture-node"]
        children = {}
        for node in nodes.values():
            children.setdefault(node.get("parent") or None, []).append(node["id"])
        roots = [node_id for node_id in children.get(None, [])]
        reachable, stack = set(), list(roots)
        while stack:
            current = stack.pop()
            if current in reachable:
                continue
            reachable.add(current)
            stack.extend(children.get(current, []))
        for node_id in sorted(set(nodes) - reachable):
            self.issues.append(issue("warning", "orphan-node", node_id, "the node is not under any application root"))
        if not roots and nodes:
            self.issues.append(issue("error", "no-root", "architecture", "no architecture node without a parent"))
        return roots, children, reachable

    def _check_units(self):
        dictionary = self.dictionary
        for requirement in self.cards["requirement"].values():
            for entry in requirement["parameters"]:
                parameter = entry["parameter"]
                if dictionary.parameter(parameter) is None:
                    self.issues.append(issue("warning", "unknown-parameter", requirement["id"],
                                             f"{parameter} is not in the parameter dictionary"))
                    continue
                if dictionary.is_categorical(parameter):
                    continue
                problem = dictionary.unit_issue(parameter, entry.get("unit"))
                if problem:
                    self.issues.append(issue("warning", "unmatched-unit", requirement["id"], problem))
        for product in self.cards["product"].values():
            skill = self.skills.get(product["productLine"])
            if skill is None:
                continue
            for rule in skill.parameters:
                if self.dictionary.is_categorical(rule["requirement"]):
                    continue
                for entry in product["specs"]:
                    if entry["parameter"] != rule["spec"]:
                        continue
                    problem = dictionary.unit_issue(rule["requirement"], entry.get("unit"))
                    if problem:
                        self.issues.append(issue("warning", "unmatched-unit", product["id"], f"{rule['spec']}: {problem}"))

    def _check_stale(self):
        today = _date(self.as_of) or datetime.date.today()
        limit = today - datetime.timedelta(days=self.stale_after_days)
        for kind, field in (("relation", "date"), ("requirement", "date"), ("product", "versionDate")):
            for card in self.cards[kind].values():
                when = _date(card.get(field))
                if when and when < limit:
                    self.issues.append(issue("warning", "stale-data", card["id"],
                                             f"{kind} data from {card[field]} is older than {self.stale_after_days} days"))

    # ---- mappings -----------------------------------------------------------------------------

    def _mappings(self):
        products = self.cards["product"]
        reviewed = {}
        for card in self.cards["mapping"].values():
            reviewed[mapping_key(card["requirement"], card["product"])] = card
        final, proposals, rejected = {}, [], []
        for key in sorted(set(self.matches) | set(reviewed)):
            match, card = self.matches.get(key), reviewed.get(key)
            stale = False
            if card:
                product_date = _date(products[card["product"]].get("versionDate"))
                card_date = _date(card.get("date"))
                stale = bool(product_date and card_date and product_date > card_date)
                if stale:
                    self.issues.append(issue("warning", "stale-mapping", card["id"],
                                             f"product {card['product']} changed on {products[card['product']]['versionDate']}, "
                                             "after this mapping was reviewed"))
            if card and not stale and card["reviewStatus"] == "rejected":
                rejected.append(key)
                continue
            if card and not stale and card["reviewStatus"] in ("confirmed", "overridden"):
                record = {
                    "key": key, "requirement": card["requirement"], "product": card["product"],
                    "verdict": card["verdict"], "status": card["reviewStatus"], "reviewed": True,
                    "basis": card["basis"], "reason": card.get("reason", ""), "card": card["id"], "date": card["date"],
                    "params": match["params"] if match else [], "precheck": match["precheck"] if match else None,
                    "productLine": products[card["product"]]["productLine"],
                    "complementary": match["complementary"] if match else [],
                }
            elif match:
                record = {
                    "key": key, "requirement": match["requirement"], "product": match["product"],
                    "verdict": match["verdict"], "status": match["judgedBy"], "reviewed": False,
                    "basis": match["basis"], "reason": match.get("modelReason", ""), "card": card["id"] if card else None,
                    "params": match["params"], "precheck": match["precheck"], "productLine": match["productLine"],
                    "complementary": match["complementary"], "stale": stale,
                }
                if match["verdict"] == "full" or (match["needsJudgment"] and match["verdict"] == "partial"):
                    if not card or stale or card["reviewStatus"] == "proposed":
                        if not (card and card["reviewStatus"] == "proposed" and card["verdict"] == match["verdict"]):
                            proposals.append(match)
            else:
                continue
            final[key] = record
        return final, proposals, rejected

    @staticmethod
    def _better(record):
        full_params = sum(1 for row in record.get("params", []) if row["result"] == "full")
        return (RANK[record["verdict"]], STATUS_RANK.get(record["status"], 0), -len(record.get("complementary", [])),
                full_params)

    # ---- outputs ------------------------------------------------------------------------------

    def run(self):
        self._check_references()
        roots, children, reachable = self._check_tree()
        self._check_units()
        self._check_stale()
        all_mappings, proposals, rejected = self._mappings()
        verdicts = {"full": 0, "partial": 0, "none": 0}
        for record in all_mappings.values():
            verdicts[record["verdict"]] += 1
        # Unreviewed "none" results are noise on the dashboard; reviewed ones stay so overrides are visible.
        mappings = {key: record for key, record in all_mappings.items() if record["verdict"] != "none" or record["reviewed"]}

        nodes = self.cards["architecture-node"]
        technologies = self.cards["technology"]
        requirements = self.cards["requirement"]
        products = self.cards["product"]
        companies = self.cards["company"]
        relations = self.cards["relation"]

        by_requirement = {}
        for record in mappings.values():
            by_requirement.setdefault(record["requirement"], []).append(record)
        for items in by_requirement.values():
            items.sort(key=lambda record: (tuple(-value for value in self._better(record)), record["product"]))

        tech_by_node, req_by_tech = {}, {}
        for technology in technologies.values():
            for node in technology["nodes"]:
                tech_by_node.setdefault(node, []).append(technology["id"])
        for requirement in requirements.values():
            req_by_tech.setdefault(requirement["technology"], []).append(requirement["id"])

        def order(node_ids):
            return sorted(node_ids, key=lambda node_id: (nodes[node_id].get("order", 1000), _sort_name(nodes[node_id]), node_id))

        tree_nodes = {}
        for node_id in order(nodes):
            node = nodes[node_id]
            node_techs = sorted(tech_by_node.get(node_id, []))
            node_reqs = sorted({req for tech in node_techs for req in req_by_tech.get(tech, [])})
            node_relations = sorted((relation for relation in relations.values() if relation["node"] == node_id),
                                    key=lambda relation: (relation["status"] != "confirmed", relation["company"]))
            mapped = []
            for req in node_reqs:
                for record in by_requirement.get(req, []):
                    if record["verdict"] != "none":
                        mapped.append({"requirement": req, "product": record["product"], "verdict": record["verdict"],
                                       "status": record["status"], "key": record["key"]})
            tree_nodes[node_id] = {
                "id": node_id, "name": node["name"], "level": node["level"], "parent": node.get("parent") or None,
                "description": node.get("description"), "children": order(children.get(node_id, [])),
                "companies": [{"company": relation["company"], "status": relation["status"], "source": relation["source"],
                               "date": relation["date"], "relation": relation["id"], "note": relation.get("note")}
                              for relation in node_relations if relation["status"] != "excluded"],
                "excluded": sum(1 for relation in node_relations if relation["status"] == "excluded"),
                "technologies": node_techs, "requirements": node_reqs, "products": mapped,
                "orphan": node_id not in reachable,
            }

        def subtree(node_id, seen=None):
            seen = seen if seen is not None else set()
            if node_id in seen:
                return seen
            seen.add(node_id)
            for child in tree_nodes[node_id]["children"]:
                subtree(child, seen)
            return seen

        for node_id, entry in tree_nodes.items():
            members = subtree(node_id)
            entry["subtree"] = {
                "companies": len({row["company"] for member in members for row in tree_nodes[member]["companies"]}),
                "requirements": len({req for member in members for req in tree_nodes[member]["requirements"]}),
                "gaps": 0,
            }

        gap_list = []
        requirement_out = {}
        for req_id in sorted(requirements):
            requirement = requirements[req_id]
            technology = technologies.get(requirement["technology"])
            req_nodes = order(technology["nodes"]) if technology else []
            ranked = by_requirement.get(req_id, [])
            best = ranked[0]["verdict"] if ranked else None
            has_full = any(record["verdict"] == "full" for record in ranked)
            requirement_out[req_id] = {**requirement, "nodes": req_nodes, "mappings": [record["key"] for record in ranked],
                                       "best": best, "gap": not has_full}
            if not has_full:
                candidates = [record for record in ranked if record["verdict"] == "partial"][:3]
                gap_list.append({
                    "requirement": req_id, "technology": requirement["technology"], "nodes": req_nodes,
                    "reason": "partial-only" if candidates else "no-candidate",
                    "best": [{"product": record["product"], "verdict": record["verdict"], "status": record["status"],
                              "key": record["key"]} for record in candidates],
                })
        gap_ids = {gap["requirement"] for gap in gap_list}
        for node_id, entry in tree_nodes.items():
            entry["gaps"] = [req for req in entry["requirements"] if req in gap_ids]
            entry["subtree"]["gaps"] = len({req for member in subtree(node_id) for req in tree_nodes[member]["requirements"]
                                            if req in gap_ids})

        technology_out = {tech_id: {**technology, "requirements": sorted(req_by_tech.get(tech_id, []))}
                          for tech_id, technology in sorted(technologies.items())}

        levels = []
        stack = list(order(roots))
        visited = set()
        while stack:
            current = stack.pop(0)
            if current in visited:
                continue
            visited.add(current)
            level = nodes[current]["level"]
            if level not in levels:
                levels.append(level)
            stack.extend(tree_nodes[current]["children"])
        for node_id in order(nodes):
            if nodes[node_id]["level"] not in levels:
                levels.append(nodes[node_id]["level"])

        company_out = {}
        for company_id in sorted(companies, key=lambda company_id: (_sort_name(companies[company_id]), company_id)):
            company = companies[company_id]
            rows = sorted((relation for relation in relations.values() if relation["company"] == company_id),
                          key=lambda relation: (relation["status"] != "confirmed", relation["node"]))
            active = [relation for relation in rows if relation["status"] != "excluded"]
            reqs = set()
            for relation in active:
                for member in subtree(relation["node"]):
                    reqs.update(tree_nodes[member]["requirements"])
            reqs = sorted(reqs)
            chosen = {}
            uncovered = []
            for req in reqs:
                candidates = [record for record in by_requirement.get(req, []) if record["verdict"] != "none"]
                if not candidates:
                    uncovered.append(req)
                    continue
                pick = candidates[0]
                slot = chosen.setdefault(pick["product"], {"product": pick["product"], "requirements": [], "verdicts": {}})
                slot["requirements"].append(req)
                slot["verdicts"][req] = pick["verdict"]
            suggested = sorted(chosen.values(), key=lambda slot: (-len(slot["requirements"]), slot["product"]))
            company_out[company_id] = {
                **company,
                "relations": [{"node": relation["node"], "status": relation["status"], "source": relation["source"],
                               "date": relation["date"], "relation": relation["id"]} for relation in rows],
                "levels": sorted({nodes[relation["node"]]["level"] for relation in active},
                                 key=lambda level: levels.index(level) if level in levels else 99),
                "requirements": reqs, "suggested": suggested, "uncovered": uncovered,
            }

        product_out = {}
        for product_id in sorted(products):
            product = products[product_id]
            keys = sorted(record["key"] for record in mappings.values() if record["product"] == product_id)
            product_out[product_id] = {**product, "mappings": keys}
        lines = []
        for line in sorted({product["productLine"] for product in products.values()} | set(self.skills)):
            skill = self.skills.get(line)
            lines.append({"name": line, "skill": skill.summary() if skill else None,
                          "products": sorted(product_id for product_id, product in products.items()
                                             if product["productLine"] == line)})

        state = self._state(mappings, gap_ids)
        changes = self._changes(state)
        errors = [item for item in self.issues if item["level"] == "error"]
        warnings = [item for item in self.issues if item["level"] == "warning"]
        counts = {}
        for item in self.issues:
            counts[item["code"]] = counts.get(item["code"], 0) + 1
        report = {"format": FORMAT, "ok": not errors, "errors": errors, "warnings": warnings, "counts": counts,
                  "ignoredCards": self.cards.ignored}

        dates = [card.get(field) for kind, field in (("relation", "date"), ("requirement", "date"),
                                                        ("product", "versionDate"), ("mapping", "date"),
                                                        ("architecture-node", "date"), ("company", "date"),
                                                        ("technology", "date"))
                 for card in self.cards[kind].values()]
        dates = sorted(date for date in dates if _date(date))
        data_date = dates[-1] if dates else (self.edition.get("createdAt") or "")[:10] or None
        sources = set()
        for kind in ("relation", "requirement", "product"):
            for card in self.cards[kind].values():
                source = card.get("source") or {}
                sources.add(source.get("url") or source.get("title"))
        status_counts = {"inferred": 0, "confirmed": 0, "excluded": 0}
        for relation in relations.values():
            status_counts[relation["status"]] += 1
        meta = {
            "format": FORMAT,
            "edition": {key: self.edition.get(key) for key in
                        ("knowledgeBaseId", "name", "type", "editionId", "kind", "createdAt", "cardCount")},
            "dataDate": data_date,
            "compiledAt": self.as_of,
            "staleAfterDays": self.stale_after_days,
            "counts": {
                "nodes": len(nodes), "roots": len(roots), "companies": len(companies), "relations": status_counts,
                "technologies": len(technologies), "requirements": len(requirements), "products": len(products),
                "mappings": verdicts, "reviewedMappings": sum(1 for record in mappings.values() if record["reviewed"]),
                "gaps": len(gap_list), "sources": len(sources - {None}), "proposals": len(proposals),
            },
            "levels": levels,
            "productLines": [line["name"] for line in lines],
            "skills": [skill.summary() for skill in self.skills.values()],
            "dictionary": {"version": self.dictionary.version,
                           "parameters": {name: {"label": entry.get("label", {}),
                                                 "unit": self.dictionary.canonical_unit(name)}
                                          for name, entry in sorted(self.dictionary.parameters.items())}},
            "model": self.model_stats,
            "validation": {"errors": len(errors), "warnings": len(warnings)},
        }
        files = {
            "tree.json": {"format": FORMAT, "levels": levels, "roots": order(roots), "nodes": tree_nodes,
                          "technologies": technology_out, "requirements": requirement_out},
            "companies.json": {"format": FORMAT, "order": list(company_out), "companies": company_out},
            "products.json": {"format": FORMAT, "productLines": lines, "products": product_out, "mappings": mappings,
                              "rejected": rejected},
            "gaps.json": {"format": FORMAT, "gaps": gap_list},
            "changes.json": changes,
            "meta.json": meta,
            "report.json": report,
        }
        return {"files": files, "state": state, "proposals": proposals, "report": report}

    # ---- diff ---------------------------------------------------------------------------------

    def _state(self, mappings, gap_ids):
        cards = self.cards
        return {
            "format": FORMAT,
            "edition": self.edition.get("editionId"),
            "compiledAt": self.as_of,
            "names": {
                "company": {key: _name(card) for key, card in cards["company"].items()},
                "node": {key: _name(card) for key, card in cards["architecture-node"].items()},
                "requirement": {key: _name(card) for key, card in cards["requirement"].items()},
                "product": {key: _name(card) for key, card in cards["product"].items()},
            },
            "relations": {f"{relation['company']}|{relation['node']}": relation["status"]
                          for relation in cards["relation"].values()},
            "products": {key: card["versionDate"] for key, card in cards["product"].items()},
            "mappings": {key: record["verdict"] for key, record in mappings.items() if record["verdict"] != "none"},
            "gaps": sorted(gap_ids),
        }

    def _changes(self, state):
        before = self.previous
        result = {"format": FORMAT, "from": before.get("edition") if before else None, "to": state["edition"],
                  "baseline": before is None, "changes": []}
        if not before:
            return result
        changes = result["changes"]
        old_names, new_names = before.get("names", {}), state["names"]

        def label(kind, key):
            return new_names.get(kind, {}).get(key) or old_names.get(kind, {}).get(key) or key

        for kind in ("company", "requirement"):
            old, new = set(old_names.get(kind, {})), set(new_names[kind])
            for key in sorted(new - old):
                changes.append({"kind": f"{kind}-added", "id": key, "label": label(kind, key)})
            for key in sorted(old - new):
                changes.append({"kind": f"{kind}-removed", "id": key, "label": label(kind, key)})
        old_rel, new_rel = before.get("relations", {}), state["relations"]
        for key in sorted(set(old_rel) | set(new_rel)):
            company, node = key.split("|", 1)
            entry = {"company": company, "node": node, "companyLabel": label("company", company),
                     "nodeLabel": label("node", node)}
            if key not in old_rel:
                changes.append({"kind": "relation-added", "after": new_rel[key], **entry})
            elif key not in new_rel:
                changes.append({"kind": "relation-removed", "before": old_rel[key], **entry})
            elif old_rel[key] != new_rel[key]:
                changes.append({"kind": "relation-status", "before": old_rel[key], "after": new_rel[key], **entry})
        old_products, new_products = before.get("products", {}), state["products"]
        for key in sorted(set(old_products) | set(new_products)):
            if key not in old_products:
                changes.append({"kind": "product-added", "id": key, "label": label("product", key),
                                "after": new_products[key]})
            elif key not in new_products:
                changes.append({"kind": "product-removed", "id": key, "label": label("product", key)})
            elif old_products[key] != new_products[key]:
                changes.append({"kind": "product-updated", "id": key, "label": label("product", key),
                                "before": old_products[key], "after": new_products[key]})
        old_map, new_map = before.get("mappings", {}), state["mappings"]
        for key in sorted(set(old_map) | set(new_map)):
            requirement, product = key.split("::", 1)
            entry = {"key": key, "requirement": requirement, "product": product,
                     "requirementLabel": label("requirement", requirement), "productLabel": label("product", product)}
            if key not in old_map:
                changes.append({"kind": "mapping-added", "after": new_map[key], **entry})
            elif key not in new_map:
                changes.append({"kind": "mapping-removed", "before": old_map[key], **entry})
            elif old_map[key] != new_map[key]:
                changes.append({"kind": "mapping-changed", "before": old_map[key], "after": new_map[key], **entry})
        old_gaps, new_gaps = set(before.get("gaps", [])), set(state["gaps"])
        for key in sorted(new_gaps - old_gaps):
            changes.append({"kind": "gap-opened", "id": key, "label": label("requirement", key)})
        for key in sorted(old_gaps - new_gaps):
            changes.append({"kind": "gap-closed", "id": key, "label": label("requirement", key)})
        return result


def compile_edition(cards, matches, dictionary, skills, edition, **options):
    return Compiler(cards, matches, dictionary, skills, edition, **options).run()
