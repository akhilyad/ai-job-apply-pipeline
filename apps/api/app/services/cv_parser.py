"""Zero-hardcoded-data heuristic CV parser for Core Candidate & Screening auto-fill."""

from __future__ import annotations

import re

SECTION_HEADING_RE = re.compile(
    r"^\s*(?:#+\s*)?("
    r"(?:professional\s+|work\s+|relevant\s+)?experience|employment(?:\s+history)?|career\s+history|berufserfahrung|"
    r"education(?:al\s+background)?|academic(?:\s+qualifications)?|ausbildung|studium|"
    r"(?:technical\s+|core\s+|key\s+)?skills|core\s+competencies|competencies|tools(?:\s*&\s*technologies)?|"
    r"technologies|tech\s+stack|kenntnisse|fähigkeiten|"
    r"languages|sprachen|"
    r"certifications?|licenses?|zertifikate|"
    r"projects?|key\s+projects|"
    r"(?:professional\s+|executive\s+)?summary|profile|about(?:\s+me)?|objective|"
    r"work\s+authorization|additional\s+information|personal\s+(?:details|information)"
    r")\s*:?\s*$",
    re.I,
)

SKIP_NAME_WORDS = {
    "curriculum", "vitae", "resume", "lebenslauf", "cv", "profile", "summary",
    "contact", "personal", "details", "information", "engineer", "developer",
    "manager", "architect", "consultant", "specialist", "analyst", "technician",
    "coordinator", "director", "lead", "senior", "junior", "intern", "controls",
    "automation", "electrical", "mechanical", "software", "project", "commissioning",
    "germany", "deutschland", "berlin", "munich", "hamburg", "frankfurt", "london",
}

CANONICAL_SKILLS = (
    "IEC 61131-3", "IEC 61850", "IEC 60870", "SCADA", "DCS", "PLC", "HMI",
    "ABB 800xA", "Siemens S7", "TIA Portal", "WinCC", "PCS 7", "Codesys",
    "Beckhoff TwinCAT", "Allen-Bradley", "Rockwell", "Studio 5000", "Modbus",
    "PROFINET", "PROFIBUS", "EtherCAT", "OPC UA", "BACnet", "DNP3", "MQTT",
    "HVDC", "MV", "HV", "GIS", "AIS", "Substation", "Switchgear", "Transformer",
    "Protection Relay", "BESS", "Solar", "PVsyst", "Data Center", "EPC",
    "EPLAN", "AutoCAD", "ETAP", "DIgSILENT PowerFactory", "PSS/E", "MATLAB",
    "Simulink", "Python", "C++", "C#", "TypeScript", "JavaScript", "React",
    "Next.js", "FastAPI", "SQL", "PostgreSQL", "Docker", "Kubernetes", "AWS",
    "Azure", "Terraform", "Git", "Linux", "FAT", "SAT", "Commissioning",
    "VFD", "P&ID", "HAZOP", "SIL", "TÜV", "PMP", "SAP", "BMS", "EMS", "BMS/EPMS",
)

COUNTRY_ALIASES = {
    "deutschland": "Germany",
    "germany": "Germany",
    "united kingdom": "United Kingdom",
    "uk": "United Kingdom",
    "united states": "United States",
    "usa": "United States",
    "schweiz": "Switzerland",
    "switzerland": "Switzerland",
    "österreich": "Austria",
    "austria": "Austria",
    "netherlands": "Netherlands",
    "nederland": "Netherlands",
    "france": "France",
    "italy": "Italy",
    "spain": "Spain",
    "poland": "Poland",
    "sweden": "Sweden",
    "norway": "Norway",
    "denmark": "Denmark",
    "belgium": "Belgium",
    "india": "India",
    "canada": "Canada",
    "australia": "Australia",
    "singapore": "Singapore",
    "uae": "United Arab Emirates",
}

DATE_RANGE_RE = re.compile(
    r"((?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+|"
    r"(?:0?[1-9]|1[0-2])[./-])?(?:19|20)\d{2})\s*(?:[-–—]|to|bis)\s*"
    r"(Present|Current|Now|Heute|Ongoing|(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+|"
    r"(?:0?[1-9]|1[0-2])[./-])?(?:19|20)\d{2})",
    re.I,
)

ROLE_KEYWORDS = (
    "Controls Engineer", "Automation Engineer", "Electrical Engineer",
    "Commissioning Engineer", "Project Engineer", "SCADA Engineer",
    "PLC Engineer", "Protection Engineer", "HVDC Engineer", "Power Systems Engineer",
    "Energy Engineer", "Solar Engineer", "Data Center Engineer", "EPC Engineer",
    "Software Engineer", "Backend Engineer", "Full Stack Engineer", "DevOps Engineer",
)


def _clean_text(raw: str) -> str:
    txt = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    txt = txt.replace("\u00a0", " ").replace("\u200b", "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in txt.split("\n")]
    return "\n".join(lines)


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for ln in lines:
        if not ln:
            continue
        m = SECTION_HEADING_RE.match(ln)
        if m:
            raw_key = m.group(1).lower()
            if "experience" in raw_key or "employment" in raw_key or "career" in raw_key or "berufserfahrung" in raw_key:
                current = "experience"
            elif "education" in raw_key or "academic" in raw_key or "ausbildung" in raw_key or "studium" in raw_key:
                current = "education"
            elif "skill" in raw_key or "competenc" in raw_key or "tool" in raw_key or "technolog" in raw_key or "stack" in raw_key or "kenntnisse" in raw_key or "fähigkeiten" in raw_key:
                current = "skills"
            elif "language" in raw_key or "sprachen" in raw_key:
                current = "languages"
            elif "summary" in raw_key or "profile" in raw_key or "about" in raw_key or "objective" in raw_key:
                current = "summary"
            elif "certif" in raw_key or "license" in raw_key or "zertifikate" in raw_key:
                current = "certifications"
            elif "authorization" in raw_key or "personal" in raw_key or "additional" in raw_key:
                current = "personal"
            else:
                current = raw_key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(ln)
    return sections


def _extract_name(lines: list[str], full_text: str) -> tuple[str, str]:
    m_lbl = re.search(r"^(?:Full\s+Name|Name)\s*[:\-]\s*([^\n|•,;]+)", full_text, re.I | re.M)
    candidates = [m_lbl.group(1).strip()] if m_lbl else []
    candidates.extend(lines[:10])

    for line in candidates:
        cleaned = re.split(r"[|•·@,]", line)[0].strip()
        if not cleaned or len(cleaned) > 55:
            continue
        if re.search(r"[@/\d]|https?:|www\.", cleaned, re.I):
            continue
        tokens = cleaned.split()
        if not (2 <= len(tokens) <= 4):
            continue
        lower_tokens = {t.lower().strip(".:,") for t in tokens}
        if lower_tokens & SKIP_NAME_WORDS:
            continue
        if all(re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'\-\.]{0,24}", t) for t in tokens):
            norm_tokens = [t.title() if t.isupper() and len(t) > 2 else t for t in tokens]
            return norm_tokens[0], " ".join(norm_tokens[1:])
    return "", ""


def _extract_phone(full_text: str) -> tuple[str, str]:
    m = re.search(r"(?:^|[\s|•:;(\[])((?:\+|00)\d{1,3})[\s.\-/()]*([\d\s.\-/()]{6,18}\d)", full_text)
    if m:
        cc = m.group(1)
        if cc.startswith("00"):
            cc = "+" + cc[2:]
        local = re.sub(r"^\(?0\)?[\s.\-]*", "", m.group(2)).strip()
        local = re.sub(r"[\s./]+", " ", local)
        digits = re.sub(r"\D", "", local)
        if 6 <= len(digits) <= 14:
            return cc, local

    m_local = re.search(r"(?:Phone|Tel(?:ephone)?|Mobile|Mobil|Telefon)\s*[:\-]?\s*(0\d[\d\s\-/()]{6,15}\d)", full_text, re.I)
    if m_local:
        return "", re.sub(r"\s+", " ", m_local.group(1)).strip()
    return "", ""


def _extract_location(header_lines: list[str], full_text: str) -> tuple[str, str, str, str]:
    street = ""
    postal = ""
    city = ""
    country = ""

    search_text = "\n".join(header_lines[:15]) if header_lines else full_text[:1200]

    # Explicit labeled fields
    m_loc = re.search(r"(?:Location|Address|Residence|Standort|Wohnort|City)\s*[:\-]\s*([^\n]+)", full_text, re.I)
    probe_lines = ([m_loc.group(1).strip()] if m_loc else []) + header_lines[:15]

    country_alt = "|".join(re.escape(c) for c in sorted(COUNTRY_ALIASES.keys(), key=len, reverse=True))
    m_city_country = re.search(
        rf"(?:^|[|•·\n])\s*(?:\d{{4,5}}\s+)?([A-ZÄÖÜ][A-Za-zÀ-ÖØ-öø-ÿ\-.\s]{{1,32}}?),\s*({country_alt})\b",
        "\n".join(probe_lines),
        re.I | re.M,
    )
    if m_city_country:
        raw_city = m_city_country.group(1).strip()
        # Drop any leading prefix like "Berlin, " already handled or label
        raw_city = re.sub(r"^(?:Location|Address|City|Standort|Wohnort)\s*[:\-]\s*", "", raw_city, flags=re.I)
        if len(raw_city.split()) <= 4 and not re.search(r"@|http", raw_city, re.I):
            city = raw_city
        country = COUNTRY_ALIASES.get(m_city_country.group(2).lower(), m_city_country.group(2))

    # German/EU 5-digit postal + city
    m_zip = re.search(r"\b(\d{5})\s+([A-ZÄÖÜ][A-Za-zäöüß\-]+(?:\s+[A-ZÄÖÜ][a-zäöüß\-]+)?)\b", search_text)
    if m_zip:
        postal = m_zip.group(1)
        if not city:
            city = m_zip.group(2).strip()
        if not country:
            country = "Germany"

    # Standalone known country in header if city wasn't matched with comma
    if not country:
        m_country = re.search(rf"\b({country_alt})\b", search_text, re.I)
        if m_country:
            country = COUNTRY_ALIASES.get(m_country.group(1).lower(), m_country.group(1))

    # Street line heuristic
    for ln in header_lines[:12]:
        if re.search(r"\b(?:street|str\.|straße|strasse|road|rd\.|avenue|ave\.|weg|platz|allee)\b", ln, re.I) and re.search(r"\d", ln):
            street = re.split(r"[|•·]", ln)[0].strip()
            break

    return street, postal, city, country


def _extract_skills(sections: dict[str, list[str]], full_text: str) -> list[str]:
    skills: list[str] = []
    seen_lower: set[str] = set()

    def _add(item: str) -> None:
        cleaned = re.sub(r"\s+", " ", item).strip(" -•·,;:*\t")
        if not cleaned or len(cleaned) < 2 or len(cleaned) > 48:
            return
        if re.search(r"@|https?:|www\.", cleaned, re.I):
            return
        low = cleaned.lower()
        if low not in seen_lower:
            seen_lower.add(low)
            skills.append(cleaned)

    for ln in sections.get("skills", []) + sections.get("certifications", []):
        # Strip leading category prefix like "PLC & SCADA: Siemens S7, TIA Portal"
        if ":" in ln:
            _, rhs = ln.split(":", 1)
            ln = rhs
        for part in re.split(r"[,|•·;/]+", ln):
            _add(part)

    for term in CANONICAL_SKILLS:
        pattern = rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])"
        if re.search(pattern, full_text, re.I):
            _add(term)

    return skills[:40]


def _extract_languages(sections: dict[str, list[str]], full_text: str) -> list[dict]:
    entries: list[dict] = []
    seen: set[str] = set()
    known_langs = ("English", "German", "Deutsch", "French", "Spanish", "Italian", "Dutch", "Polish", "Hindi", "Arabic", "Mandarin", "Portuguese")

    lang_lines = sections.get("languages", [])
    for ln in lang_lines:
        for chunk in re.split(r"[|•·,;]+", ln):
            chunk = chunk.strip()
            if not chunk:
                continue
            m = re.match(r"^([A-Za-zÀ-ÖØ-öø-ÿ]+)\s*(?:[-–:/(]\s*(.+?)\)?)?$", chunk)
            if m and m.group(1).title() in known_langs:
                lang_name = "German" if m.group(1).lower() == "deutsch" else m.group(1).title()
                prof = (m.group(2) or "Proficient").strip(" ()-–:")
                if lang_name not in seen:
                    seen.add(lang_name)
                    entries.append({"language": lang_name, "proficiency": prof})

    if not entries:
        for lang in known_langs:
            m = re.search(
                rf"\b{lang}\b\s*(?:\(([^)]{{2,28}})\)|[-–:]\s*(Native|Fluent|Mother tongue|C[12]|B[12]|A[12]|Intermediate|Basic|Muttersprache))",
                full_text,
                re.I,
            )
            if m:
                lang_name = "German" if lang == "Deutsch" else lang
                prof = (m.group(1) or m.group(2) or "Proficient").strip()
                if lang_name not in seen:
                    seen.add(lang_name)
                    entries.append({"language": lang_name, "proficiency": prof})
    return entries


def _extract_experience(sections: dict[str, list[str]]) -> list[dict]:
    lines = sections.get("experience", [])
    if not lines:
        return []

    entries: list[dict] = []
    current: dict | None = None

    for ln in lines:
        m_date = DATE_RANGE_RE.search(ln)
        is_bullet = bool(re.match(r"^[•\-\*▪◦]\s+", ln))
        if m_date and not is_bullet:
            if current:
                entries.append(current)
            before = ln[:m_date.start()].strip(" |-–•,")
            parts = [p.strip() for p in re.split(r"\s*[|@–—]\s*|\s+at\s+", before) if p.strip()]
            job_title = parts[0] if parts else before or "Engineer"
            company = parts[1] if len(parts) > 1 else ""
            current = {
                "job_title": job_title[:120],
                "company": company[:120],
                "location": "",
                "from_date": m_date.group(1).strip(),
                "to_date": m_date.group(2).strip(),
                "bullets": [],
            }
        elif current is not None:
            clean_b = re.sub(r"^[•\-\*▪◦]\s+", "", ln).strip()
            if not current["company"] and not is_bullet and len(clean_b) < 70 and not current["bullets"]:
                current["company"] = clean_b
            elif len(clean_b) > 12:
                current["bullets"].append(clean_b)

    if current:
        entries.append(current)
    return entries[:6]


def _extract_education(sections: dict[str, list[str]]) -> list[dict]:
    lines = sections.get("education", [])
    if not lines:
        return []

    entries: list[dict] = []
    deg_re = re.compile(r"\b(?:B\.?Sc|M\.?Sc|B\.?Tech|M\.?Tech|B\.?Eng|M\.?Eng|Bachelor|Master|Ph\.?D|Diplom|MBA|Associate)\b", re.I)
    for idx, ln in enumerate(lines):
        if deg_re.search(ln) or re.search(r"\b(?:University|Universität|Hochschule|Institute|College|TU\s+[A-Z])\b", ln, re.I):
            parts = [p.strip() for p in re.split(r"\s*[|–—]\s*", DATE_RANGE_RE.sub("", ln).strip(" |-–")) if p.strip()]
            degree = parts[0] if parts else ln
            inst = parts[1] if len(parts) > 1 else ""
            if not inst and idx + 1 < len(lines) and not deg_re.search(lines[idx + 1]):
                inst = DATE_RANGE_RE.sub("", lines[idx + 1]).strip(" |-–")
            entries.append({"degree": degree[:120], "institution": inst[:120], "location": ""})
        if len(entries) >= 4:
            break
    return entries


def parse_cv_text(raw_text: str, filename: str = "") -> dict:
    """Parse candidate contact, screening, skills, experience, and education from CV text."""
    text = _clean_text(raw_text)
    if not text:
        return {}

    lines = [ln for ln in text.split("\n") if ln.strip()]
    sections = _split_sections(lines)
    header_lines = sections.get("header", lines[:15])

    parsed: dict = {}

    first_name, last_name = _extract_name(header_lines, text)
    if first_name:
        parsed["first_name"] = first_name
    if last_name:
        parsed["last_name"] = last_name

    m_email = re.search(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b", text)
    if m_email:
        parsed["email"] = m_email.group(1).lower()

    m_li = re.search(r"(?:https?://)?(?:[a-z]{2,3}\.)?(linkedin\.com/in/[A-Za-z0-9\-_.%~]+)", text, re.I)
    if m_li:
        parsed["linkedin_url"] = f"https://www.{m_li.group(1).rstrip('.,;/')}"

    for m_url in re.finditer(r"https?://[^\s<>\"')]+", text, re.I):
        url = m_url.group(0).rstrip(".,;/")
        if "linkedin.com" not in url.lower():
            parsed["portfolio_url"] = url
            break

    cc, phone_num = _extract_phone(text)
    if cc:
        parsed["phone_country_code"] = cc
    if phone_num:
        parsed["phone_number"] = phone_num

    street, postal, city, country = _extract_location(header_lines, text)
    if street:
        parsed["street"] = street
    if postal:
        parsed["postal_code"] = postal
    if city:
        parsed["city"] = city
    if country:
        parsed["country"] = country

    m_nat = re.search(r"(?:Nationality|Citizenship|Staatsangeh[öo]rigkeit)\s*[:\-]\s*([^\n|•,;]{2,40})", text, re.I)
    if m_nat:
        parsed["nationality"] = m_nat.group(1).strip()

    # Work permit / visa authorization
    m_permit = re.search(
        r"(?:Work\s*(?:Permit|Authorization|Status)|Residence\s*Permit|Visa\s*Status|Aufenthaltstitel|Arbeitserlaubnis)\s*[:\-]\s*([^\n|•;]{3,90})",
        text,
        re.I,
    )
    if m_permit:
        parsed["work_permit_status"] = m_permit.group(1).strip()
    else:
        for phrase_pat, label in (
            (r"\bNiederlassungserlaubnis\b", "Permanent Residence (Niederlassungserlaubnis)"),
            (r"\bPermanent\s+Residen(?:ce|t)\b", "Permanent Residence"),
            (r"\bEU\s+Blue\s+Card\b|\bBlaue\s+Karte\s+EU\b", "EU Blue Card"),
            (r"\bEU\s+Citizen(?:ship)?\b", "EU Citizen"),
            (r"\bUnrestricted\s+Work\s+(?:Permit|Authorization)\b", "Unrestricted Work Permit"),
        ):
            if re.search(phrase_pat, text, re.I):
                parsed["work_permit_status"] = label
                break

    if parsed.get("work_permit_status"):
        m_pdate = re.search(
            r"(?:valid\s+(?:until|till|through|to)|expires?|befristet\s+bis|end\s+date)\s*[:\-]?\s*(\d{2}[./-]\d{2}[./-]\d{4}|\d{4}-\d{2}-\d{2}|\d{2}/\d{4})",
            text,
            re.I,
        )
        if m_pdate:
            parsed["work_permit_end_date"] = m_pdate.group(1).strip()

    if re.search(r"\b(?:no\s+(?:visa\s+)?sponsorship(?:\s+required)?|without\s+(?:visa\s+)?sponsorship|do\s+not\s+require\s+(?:visa\s+)?sponsorship|permanent\s+residen|niederlassungserlaubnis|eu\s+citizen)\b", text, re.I):
        parsed["requires_sponsorship"] = "No"
    elif re.search(r"\brequire(?:s)?\s+(?:visa\s+)?sponsorship\b", text, re.I):
        parsed["requires_sponsorship"] = "Yes"

    m_notice = re.search(r"(?:Notice\s*Period|Availability|Available\s*(?:from)?|K[üu]ndigungsfrist|Verf[üu]gbarkeit)\s*[:\-]\s*([^\n|•;]{2,40})", text, re.I)
    if m_notice:
        parsed["notice_period"] = m_notice.group(1).strip()
    elif re.search(r"\b(?:available\s+immediately|immediately\s+available|ab\s+sofort)\b", text, re.I):
        parsed["notice_period"] = "Immediately"

    m_sal = re.search(r"(?:Salary\s*Expectation|Expected\s*Salary|Desired\s*Salary|Gehaltsvorstellung)\s*[:\-]\s*([^\n|•;]{2,40})", text, re.I)
    if m_sal:
        parsed["salary_expectation"] = m_sal.group(1).strip()

    m_travel = re.search(r"(?:Willingness\s*to\s*travel|Travel(?:\s+willingness)?|Reisebereitschaft)\s*[:\-]?\s*(\d{1,3}\s*%)", text, re.I)
    if m_travel:
        parsed["travel_percentage"] = re.sub(r"\s+", "", m_travel.group(1))

    if re.search(r"\b(?:willing\s+to\s+relocate|open\s+to\s+relocation|relocation\s*:\s*yes)\b", text, re.I):
        parsed["willing_to_relocate"] = "Yes"
    elif re.search(r"\bnot\s+willing\s+to\s+relocate\b", text, re.I):
        parsed["willing_to_relocate"] = "No"

    skills = _extract_skills(sections, text)
    if skills:
        parsed["skills"] = skills

    exp_entries = _extract_experience(sections)
    if exp_entries:
        parsed["experience_entries"] = exp_entries

    edu_entries = _extract_education(sections)
    if edu_entries:
        parsed["education_entries"] = edu_entries

    lang_entries = _extract_languages(sections, text)
    if lang_entries:
        parsed["languages"] = lang_entries

    # Build target_keywords from detected role titles + top skills
    kw_list: list[str] = []
    seen_kw: set[str] = set()
    for role in ROLE_KEYWORDS:
        if re.search(rf"\b{re.escape(role)}\b", text, re.I) and role.lower() not in seen_kw:
            seen_kw.add(role.lower())
            kw_list.append(role)
    for exp in exp_entries:
        t = exp.get("job_title", "").strip()
        if t and len(t) <= 45 and t.lower() not in seen_kw:
            seen_kw.add(t.lower())
            kw_list.append(t)
    for sk in skills[:8]:
        if sk.lower() not in seen_kw:
            seen_kw.add(sk.lower())
            kw_list.append(sk)
    if kw_list:
        parsed["target_keywords"] = kw_list[:12]

    return parsed
