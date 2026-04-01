from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, RoleExtraction, EducationExtraction
from app.services.query_engine import QueryStrategy


class BackgroundFacet(BaseFacet):
    name = "background"

    def query_strategies(self) -> list[QueryStrategy]:
        return [
            QueryStrategy(template='"{person}" "{company}" career biography experience', priority=1),
            QueryStrategy(template='"{person}" LinkedIn professional profile', priority=1),
            QueryStrategy(template='"{person}" founder CEO executive biography', priority=2),
            QueryStrategy(template='"{person}" interview speaker conference', priority=2),
            QueryStrategy(template='"{person}" "{company}" appointed hired promoted', priority=3),
        ]

    async def _extract_page(self, content, company, persons, source_url, source_query) -> list[FindingCreate]:
        if not content.strip():
            return []

        findings = []
        for person in persons:
            roles = await self.extractor.extract(
                content=content,
                response_model=list[RoleExtraction],
                prompt=(
                    f"Extract work roles and career history for '{person}' from the text. "
                    "Include title, company, and years. "
                    "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
                ),
            )
            for role in (roles if isinstance(roles, list) else []):
                confidence = role.confidence if role.confidence is not None else 0.7
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="background",
                    category="role", content=role.model_dump(exclude_none=True, exclude={"confidence"}),
                    source_url=source_url, source_query=source_query,
                    confidence=confidence, extraction_method="crawl4ai_llm",
                    provenance_chain=[{"url": source_url, "query": source_query}],
                ))

            education = await self.extractor.extract(
                content=content,
                response_model=list[EducationExtraction],
                prompt=(
                    f"Extract education history for '{person}' from the text. "
                    "Include institution, degree, field, year. "
                    "Rate your confidence from 0.0 to 1.0 in the 'confidence' field for each item."
                ),
            )
            for edu in (education if isinstance(education, list) else []):
                confidence = edu.confidence if edu.confidence is not None else 0.7
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="background",
                    category="education", content=edu.model_dump(exclude_none=True, exclude={"confidence"}),
                    source_url=source_url, source_query=source_query,
                    confidence=confidence, extraction_method="crawl4ai_llm",
                    provenance_chain=[{"url": source_url, "query": source_query}],
                ))
        return findings
