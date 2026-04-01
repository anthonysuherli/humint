from app.facets.base import BaseFacet
from app.schemas.findings import FindingCreate, RoleExtraction, EducationExtraction


class BackgroundFacet(BaseFacet):
    name = "background"

    async def _search(self, company: str, persons: list[str]) -> list[dict]:
        results = []
        for person in persons:
            results.extend(await self.search.search(f'"{person}" "{company}" career biography experience'))
        return results

    async def _extract(self, company, persons, search_results, pages) -> list[FindingCreate]:
        content = "\n\n---\n\n".join(pages) if pages else "\n".join(
            r.get("content", "") for r in search_results
        )
        if not content.strip():
            return []

        findings = []
        for person in persons:
            roles = await self.extractor.extract(
                content=content,
                response_model=list[RoleExtraction],
                prompt=f"Extract work roles and career history for '{person}' from the text. Include title, company, and years.",
            )
            for role in (roles if isinstance(roles, list) else []):
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="background",
                    category="role", content=role.model_dump(exclude_none=True),
                    source_url=search_results[0].get("url", "") if search_results else "",
                    confidence=0.7 if pages else 0.5,
                    extraction_method="crawl4ai_llm" if pages else "tavily_summary",
                ))

            education = await self.extractor.extract(
                content=content,
                response_model=list[EducationExtraction],
                prompt=f"Extract education history for '{person}' from the text. Include institution, degree, field, year.",
            )
            for edu in (education if isinstance(education, list) else []):
                findings.append(FindingCreate(
                    entity_type="person", entity_name=person, facet="background",
                    category="education", content=edu.model_dump(exclude_none=True),
                    source_url=search_results[0].get("url", "") if search_results else "",
                    confidence=0.7 if pages else 0.5,
                    extraction_method="crawl4ai_llm" if pages else "tavily_summary",
                ))
        return findings
