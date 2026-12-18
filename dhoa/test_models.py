import json
import re
import unittest
from pathlib import Path

import msgspec

import dhoa_models_generated as models

DOCS = Path(__file__).resolve().parent / "_oadocs"


def documented_json(page):
    markdown = (DOCS / "content" / page).read_text()
    return re.search(r"```json\n(.+?)\n```", markdown, re.DOTALL)[1].encode()


class ModelTests(unittest.TestCase):
    def assert_round_trip(self, model, payload):
        value = msgspec.json.decode(payload, type=model)
        self.assertEqual(json.loads(msgspec.json.encode(value)), json.loads(payload))
        return value

    def test_every_struct_builds_a_decoder(self):
        for name, model in vars(models).items():
            if isinstance(model, type) and issubclass(model, models.Struct):
                with self.subTest(model=name):
                    msgspec.json.Decoder(model)

    def test_list_envelopes_match_openapi(self):
        schemas = json.loads((DOCS / "public/openapi.json").read_text())["components"][
            "schemas"
        ]
        for name, schema in schemas.items():
            if not name.endswith("ListResponse"):
                continue
            with self.subTest(model=name):
                model = getattr(models, name)
                self.assertCountEqual(
                    model.__struct_encode_fields__, schema["properties"]
                )
                # A singleton empty object exercises the concrete result type.
                page = self.assert_round_trip(model, b'{"meta":{},"results":[{}]}')
                item_ref = schema["properties"]["results"]["items"]["$ref"]
                item_model = getattr(models, item_ref.rsplit("/", 1)[1])
                self.assertIs(type(page.results[0]), item_model)
                self.assertIsInstance(page.meta, models.ListMeta)
                with self.assertRaises(msgspec.ValidationError):
                    msgspec.json.decode(b'{"results":[1]}', type=model)

    def test_documented_selected_works_decode_through_both_entry_points(self):
        payload = documented_json("api/selecting-fields.md")
        for model in (models.WorksListResponse, models.ListResponse[models.Work]):
            with self.subTest(model=model):
                page = self.assert_round_trip(model, payload)
                self.assertIsInstance(page.results[0], models.Work)
                self.assertIs(page.results[0].publication_year, msgspec.UNSET)
                self.assertIs(page.meta, msgspec.UNSET)

    def test_documented_grouping_and_cursor_end(self):
        page = self.assert_round_trip(
            models.WorksListResponse, documented_json("api/grouping.md")
        )
        self.assertIsInstance(page.group_by[0], models.GroupByResult)
        self.assertIs(page.results, msgspec.UNSET)
        end = self.assert_round_trip(
            models.ListResponse[models.Work],
            b'{"meta":{"page":null,"next_cursor":null},"results":[]}',
        )
        self.assertIsNone(end.meta.next_cursor)
        self.assertIsNone(end.meta.page)

    def test_documented_autocomplete_and_references(self):
        for model, page in (
            (models.AutocompleteResponse, "api/autocomplete.md"),
            (models.ReferencesResponse, "data/works/references.md"),
        ):
            with self.subTest(model=model):
                response = self.assert_round_trip(model, documented_json(page))
                if model is models.AutocompleteResponse:
                    self.assertIsInstance(response.meta, models.AutocompleteMeta)

    def test_documented_aboutness_and_field_alias(self):
        example = json.loads(documented_json("api/tag-aboutness.md"))
        # The docs abbreviate the topics list with a placeholder object.
        example["topics"] = [example["primary_topic"]]
        response = self.assert_round_trip(
            models.TextAboutnessResponse, msgspec.json.encode(example)
        )
        self.assertIsInstance(response.keywords[0], models.WorkKeyword)
        self.assertIsInstance(response.primary_topic.field_, models.DehydratedField)
        self.assertIsInstance(response.meta, models.TextAboutnessMeta)
        for model, meta in (
            (models.TextAboutnessResponse, {"topics_count": 0}),
            (models.TextTopicsResponse, {"count": 0}),
        ):
            with self.subTest(model=model):
                self.assert_round_trip(
                    model,
                    msgspec.json.encode(
                        {"meta": {**meta, "note": "No topic found"}, "topics": []}
                    ),
                )

    def test_shared_counts_and_summary_stats_keep_documented_fields(self):
        annual_counts = b'{"counts_by_year":[{"year":2025,"works_count":4,"oa_works_count":0,"cited_by_count":8}]}'
        for model in (models.Author, models.Source, models.Institution, models.Funder):
            with self.subTest(model=model):
                entity = self.assert_round_trip(model, annual_counts)
                self.assertEqual(entity.counts_by_year[0].oa_works_count, 0)
        work = self.assert_round_trip(
            models.Work, b'{"counts_by_year":[{"year":2025,"cited_by_count":8}]}'
        )
        self.assertIsInstance(work.counts_by_year[0], models.WorkCitationCountsByYear)
        publisher = self.assert_round_trip(
            models.Publisher, b'{"counts_by_year":[{"year":2025,"works_count":2}]}'
        )
        self.assertIsInstance(publisher.counts_by_year[0], models.EntityCountsByYear)

        for model, stats_model in (
            (models.Publisher, models.PublisherSummaryStats),
            (models.Funder, models.FunderSummaryStats),
        ):
            with self.subTest(model=model):
                entity = self.assert_round_trip(
                    model,
                    b'{"summary_stats":{"2yr_mean_citedness":1.5,"h_index":null,"i10_index":4.0}}',
                )
                self.assertIsInstance(entity.summary_stats, stats_model)
                self.assertEqual(entity.summary_stats.field_2yr_mean_citedness, 1.5)
        with self.assertRaises(msgspec.ValidationError):
            msgspec.json.decode(
                b'{"summary_stats":{"h_index":null}}', type=models.Author
            )

    def test_shared_apc_fields_keep_types_and_nullability(self):
        payload = b'{"apc_list":{"value":1200.0,"currency":"EUR","value_usd":1300.0},"apc_paid":null}'
        work = self.assert_round_trip(models.Work, payload)
        self.assertIsInstance(work.apc_list, models.ApcList)
        self.assertIsNone(work.apc_paid)
        with self.assertRaises(msgspec.ValidationError):
            msgspec.json.decode(b'{"apc_paid":{"value":"1200"}}', type=models.Work)

    def test_source_accepts_documented_metadata_type(self):
        source = self.assert_round_trip(models.Source, b'{"type":"metadata"}')
        self.assertIs(source.type, models.SourceKind.metadata)
        institution = self.assert_round_trip(
            models.Institution, b'{"type":"education"}'
        )
        self.assertIs(institution.type, models.InstitutionKind.education)

    def test_affiliation_shapes_stay_distinct(self):
        work = self.assert_round_trip(
            models.Work,
            b'{"authorships":[{"affiliations":[{"raw_affiliation_string":"Example University","institution_ids":["https://openalex.org/I1"]}]}]}',
        )
        self.assertIsInstance(
            work.authorships[0].affiliations[0], models.AuthorshipAffiliation
        )
        author = self.assert_round_trip(
            models.Author,
            b'{"affiliations":[{"institution":{"id":"https://openalex.org/I1"},"years":[2025]}]}',
        )
        self.assertIsInstance(author.affiliations[0], models.AuthorAffiliation)
        self.assertEqual(author.affiliations[0].years, [2025])
        award = self.assert_round_trip(
            models.AwardFull,
            b'{"lead_investigator":{"affiliation":{"name":"Example University","country":"US","ids":[{"id":null,"type":"ror","asserted_by":"funder"}]},"author":{"id":"https://openalex.org/A1","display_name":null,"orcid":null}}}',
        )
        investigator = award.lead_investigator
        self.assertIsInstance(investigator.affiliation, models.InvestigatorAffiliation)
        self.assertIsInstance(
            investigator.affiliation.ids[0], models.InvestigatorAffiliationIdentifier
        )
        self.assertIsInstance(investigator.author, models.InvestigatorAuthor)
        self.assertIsNone(investigator.author.display_name)

    def test_identifier_models_follow_their_parent_entities(self):
        for parent, id_model, ids in (
            (models.Work, models.WorkIds, {"doi": "https://doi.org/10.1000/test"}),
            (models.Author, models.AuthorIds, {"orcid": None}),
            (models.Source, models.SourceIds, {"issn": ["2167-8359"], "mag": "12"}),
            (models.Institution, models.InstitutionIds, {"mag": 12, "grid": None}),
            (
                models.Topic,
                models.TopicIds,
                {"wikipedia": "https://en.wikipedia.org/wiki/Diabetes"},
            ),
            (models.Keyword, models.KeywordIds, {"wikidata": None}),
            (models.Publisher, models.PublisherIds, {"ror": None}),
            (models.Funder, models.FunderIds, {"crossref": "1234"}),
            (
                models.Domain,
                models.TopicHierarchyIds,
                {"wikidata": "https://www.wikidata.org/wiki/Q1"},
            ),
            (models.Field, models.TopicHierarchyIds, {}),
            (models.Subfield, models.TopicHierarchyIds, {}),
            (models.Sdg, models.SdgIds, {"un": "https://metadata.un.org/sdg/3"}),
            (
                models.Country,
                models.CountryIds,
                {"iso": "https://www.iso.org/obp/ui/#iso:code:3166:US"},
            ),
            (
                models.Continent,
                models.ContinentIds,
                {"wikidata": "https://www.wikidata.org/wiki/Q49"},
            ),
            (models.Concept, models.ConceptIds, {"mag": None}),
            (models.ContributorRole, models.ContributorRoleIds, {"credit": None}),
        ):
            with self.subTest(model=parent):
                entity = self.assert_round_trip(
                    parent, msgspec.json.encode({"ids": ids})
                )
                self.assertIs(type(entity.ids), id_model)
        for model, payload in (
            (models.Continent, b'{"ids":{"wikidata":null}}'),
            (models.Source, b'{"ids":{"mag":12}}'),
            (models.Institution, b'{"ids":{"mag":"12"}}'),
        ):
            with self.subTest(model=model), self.assertRaises(msgspec.ValidationError):
                msgspec.json.decode(payload, type=model)

        location = self.assert_round_trip(
            models.LocationRecord,
            b'{"ids":[{"id":"10.1000/test","namespace":"doi","relationship":null}]}',
        )
        self.assertIsInstance(location.ids[0], models.LocationIdentifier)

    def test_hierarchy_references_share_types_and_keep_wire_names(self):
        ids = {"domain": {"id": "1"}, "field": {"id": "11"}, "subfield": {"id": "1101"}}
        for model, keys in (
            (models.WorkTopic, ("domain", "field", "subfield")),
            (models.Topic, ("domain", "field", "subfield")),
            (models.Subfield, ("domain", "field")),
            (models.Field, ("domain",)),
        ):
            with self.subTest(model=model):
                value = self.assert_round_trip(
                    model, msgspec.json.encode({key: ids[key] for key in keys})
                )
                self.assertIs(type(value.domain), models.DehydratedDomain)
                if "field" in keys:
                    self.assertIs(type(value.field_), models.DehydratedField)
                if "subfield" in keys:
                    self.assertIs(type(value.subfield), models.DehydratedSubfield)

        for model, topic_model in (
            (models.Author, models.AuthorTopicCount),
            (models.Source, models.SourceTopicCount),
            (models.Institution, models.InstitutionTopicCount),
        ):
            with self.subTest(model=model):
                value = self.assert_round_trip(model, b'{"topics":[{"count":4}]}')
                self.assertIs(type(value.topics[0]), topic_model)

    def test_standard_terms_share_the_same_model_where_fields_match(self):
        payload = b'{"standard_terms":[{"vocabulary":"MARC relators","term":"edt","url":"http://id.loc.gov/vocabulary/relators/edt"}]}'
        for model in (models.ContributorRole, models.AuthorType):
            with self.subTest(model=model):
                value = self.assert_round_trip(model, payload)
                self.assertIs(type(value.standard_terms[0]), models.StandardTerm)
        value = self.assert_round_trip(
            models.LinkType,
            b'{"standard_terms":[{"term":"isReviewOf","match":"exact"}]}',
        )
        self.assertIs(type(value.standard_terms[0]), models.LinkTypeStandardTerm)

    def test_other_renamed_nested_models_use_the_same_wire_shapes(self):
        award = self.assert_round_trip(
            models.AwardFull,
            b'{"funder":{"doi":null},"parent_awards":[{"funder":{"id":null}}]}',
        )
        self.assertIsInstance(award.funder, models.AwardFunder)
        self.assertIsInstance(award.parent_awards[0].funder, models.ParentAwardFunder)
        country = self.assert_round_trip(models.Country, b'{"continent":{"id":"Q49"}}')
        self.assertIsInstance(country.continent, models.DehydratedContinent)
        batch = self.assert_round_trip(
            models.CollectionImport,
            b'{"status":"failed","error":{"code":"failed","message":"Import failed"}}',
        )
        self.assertIsInstance(batch.error, models.CollectionImportError)
        work = self.assert_round_trip(
            models.Work,
            b'{"concepts":[{"score":0.5}],"study_designs":[{"id":"https://openalex.org/study-designs/cohort"}]}',
        )
        self.assertIsInstance(work.concepts[0], models.ScoredConcept)
        self.assertIs(type(work.study_designs[0]), models.DehydratedEntity)
        tags = self.assert_round_trip(
            models.TextTopicsResponse, b'{"meta":{"count":0}}'
        )
        self.assertIsInstance(tags.meta, models.TextTaggingMeta)


if __name__ == "__main__":
    unittest.main()
