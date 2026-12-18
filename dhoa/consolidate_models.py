"""Consolidate datamodel-codegen output without rewriting its documentation."""

import ast
import re
import sys
from pathlib import Path


def class_nodes(source):
    return {
        node.name: node
        for node in ast.parse(source).body
        if isinstance(node, ast.ClassDef)
    }


def share_fields(source, base, names, count):
    """Share an identical field prefix while keeping each class and its docs."""
    nodes = class_nodes(source)
    lines = source.splitlines(keepends=True)

    def prefix(node):
        body = node.body
        if ast.get_docstring(node, clean=False) is not None:
            body = body[1:]
        fields = body[:count]
        if (
            len(fields) != count
            or any(not isinstance(field, ast.AnnAssign) for field in fields)
            or isinstance(next(iter(body[count:]), None), ast.Expr)
        ):
            raise ValueError(f"Expected {count} undocumented fields in {node.name}")
        return fields

    fields = prefix(nodes[names[0]])
    declarations = [ast.dump(field) for field in fields]
    base_fields = lines[fields[0].lineno - 1 : fields[-1].end_lineno]
    for node in sorted((nodes[name] for name in names), key=lambda n: -n.lineno):
        fields = prefix(node)
        if [ast.dump(field) for field in fields] != declarations:
            raise ValueError(f"{node.name} no longer shares the fields of {base}")
        if [ast.unparse(parent) for parent in node.bases] != ["Struct"]:
            raise ValueError(f"Unexpected bases for {node.name}")
        lines[node.lineno - 1] = f"class {node.name}({base}):\n"
        empty = len(node.body) == count
        lines[fields[0].lineno - 1 : fields[-1].end_lineno] = (
            ["    pass\n"] if empty else []
        )

    first = min(nodes[name].lineno for name in names) - 1
    lines[first:first] = [f"class {base}(Struct):\n", *base_fields, "\n", "\n"]
    return "".join(lines)


def share_list_responses(source):
    lines = source.splitlines(keepends=True)
    responses = []
    for node in reversed(list(class_nodes(source).values())):
        if not node.name.endswith("ListResponse"):
            continue
        fields = [ast.unparse(field) for field in node.body]
        if len(fields) not in (2, 3):
            raise ValueError(f"Unexpected envelope for {node.name}")
        item = re.fullmatch(r"results: list\[(\w+)\] \| UnsetType = UNSET", fields[1])
        group_by = ["group_by: list[GroupByResult] | UnsetType = UNSET"]
        if (
            fields[0] != "meta: MetaModel | UnsetType = UNSET"
            or item is None
            or fields[2:] not in ([], group_by)
        ):
            raise ValueError(f"Unexpected envelope for {node.name}")
        base = "ListResponse" if fields[2:] else "_PagedResponse"
        responses.append(f"class {node.name}({base}[{item[1]}]):\n    pass\n")
        del lines[node.lineno - 1 : node.end_lineno]
    generic_responses = """
class _PagedResponse[Item](Struct):
    meta: MetaModel | UnsetType = UNSET
    results: list[Item] | UnsetType = UNSET


class ListResponse[Item](_PagedResponse[Item]):
    group_by: list[GroupByResult] | UnsetType = UNSET
"""
    return (
        "".join(lines).rstrip()
        + "\n\n"
        + generic_responses
        + "\n\n"
        + "\n\n".join(reversed(responses))
    )


def adjust_documented_fields(source):
    # The OpenAPI copy omits these fields from some inline schemas.
    changes = {
        "Author": ("counts_by_year", "CountsByYearItem1", "CountsByYearWithOpenAccess"),
        "Funder": ("counts_by_year", "CountsByYearItem1", "CountsByYearWithOpenAccess"),
        "Institution": (
            "counts_by_year",
            "CountsByYearItem1",
            "CountsByYearWithOpenAccess",
        ),
        "Source": ("counts_by_year", "CountsByYearItem1", "CountsByYearWithOpenAccess"),
        "MetaModel": ("page", "Annotated[int,", "Annotated[int | None,"),
    }
    for name in (
        "AwardFull",
        "TextAboutnessResponse",
        "TextKeywordsResponse",
        "Topic3",
        "Work",
    ):
        changes[name] = ("keywords", "SustainableDevelopmentGoal", "WorkKeyword")

    additions = {
        "Meta1": "    page: int | UnsetType = UNSET\n    per_page: int | UnsetType = UNSET\n",
        "Meta2": "    note: str | UnsetType = UNSET\n",
        "Meta3": "    note: str | UnsetType = UNSET\n",
        "Type": '    metadata = "metadata"\n',
        "CountsByYearItem1": (
            "\n\nclass CountsByYearWithOpenAccess(CountsByYearItem1):\n"
            "    oa_works_count: int | UnsetType = UNSET\n"
        ),
    }

    lines = source.splitlines(keepends=True)
    for node in reversed(list(class_nodes(source).values())):
        if node.name in changes:
            name, before, after = changes.pop(node.name)
            field = next(
                field
                for field in node.body
                if isinstance(field, ast.AnnAssign) and field.target.id == name
            )
            start = field.annotation.lineno - 1
            end = field.annotation.end_lineno
            annotation = "".join(lines[start:end])
            if before not in annotation:
                raise ValueError(f"Unexpected annotation for {node.name}.{name}")
            lines[start:end] = annotation.replace(before, after, 1).splitlines(True)
        if node.name in additions:
            lines.insert(node.end_lineno, additions.pop(node.name))
    if changes or additions:
        raise ValueError(f"Missing classes: {changes.keys() | additions.keys()}")
    return "".join(lines)


def consolidate(source):
    source = share_fields(source, "_ArticleProcessingCharge", ["ApcList", "ApcPaid"], 3)
    source = share_fields(source, "_ErrorDetails", ["CannotAlert", "Error1"], 2)
    source = share_fields(
        source,
        "DehydratedEntity",
        [
            "Continent",
            "DehydratedFunder",
            "DehydratedInstitution",
            "DehydratedSource",
            "Domain",
            "Domain6",
            "Domain9",
            "Field",
            "Field6",
            "Field9",
            "ParentPublisher",
            "ParentWork",
            "PullNoticeWork",
            "StudyDesign",
            "Subfield",
            "Subfield6",
            "SustainableDevelopmentGoal",
            "Topic",
            "Topic1",
            "Topic2",
            "TopicShareItem",
            "WorkTopic",
        ],
        2,
    )
    source = share_fields(
        source,
        "_OpenAlexIds",
        [
            "Ids",
            "Ids1",
            "Ids11",
            "Ids12",
            "Ids13",
            "Ids14",
            "Ids15",
            "Ids2",
            "Ids3",
            "Ids4",
            "Ids5",
            "Ids6",
            "Ids7",
            "Ids8",
        ],
        1,
    )
    source = share_fields(
        source, "_OrganizationSummaryStats", ["SummaryStats3", "SummaryStats4"], 3
    )
    source = source.replace(
        "class SustainableDevelopmentGoal(DehydratedEntity):\n    score: float | UnsetType = UNSET",
        "class _ScoredEntity(DehydratedEntity):\n    score: float | UnsetType = UNSET\n\n\n"
        "class SustainableDevelopmentGoal(_ScoredEntity):\n    pass\n\n\n"
        "class WorkKeyword(_ScoredEntity):\n    pass",
        1,
    )
    return share_list_responses(adjust_documented_fields(source))


if __name__ == "__main__":
    sys.stdout.write(consolidate(Path(sys.argv[1]).read_text()))
