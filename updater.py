import requests
from google.cloud import firestore
from db_core import db

def extract_list(api_data):
    """API-дан келген мәліметтің ішінен нақты тізімді (list) тауып алатын ақылды функция"""
    if isinstance(api_data, list):
        return api_data
    elif isinstance(api_data, dict):
        # Егер мәлімет қорап (dict) болса, ішінен тізімді іздейміз
        for key, value in api_data.items():
            if isinstance(value, list):
                return value
    # Егер ешнәрсе табылмаса, бос тізім қайтарады
    return []

def _batch_write_docs(collection_name: str, items: list, batch_size: int = 350):
    """Firestore-ға 350 данадан топтап (batch) жазу — 10 есе жылдам әрі сенімді."""
    written = 0
    errors = 0
    valid = []
    for idx, doc in enumerate(items):
        if isinstance(doc, dict):
            doc_id = str(doc.get("id", idx))
            valid.append((doc_id, doc))

    for i in range(0, len(valid), batch_size):
        chunk = valid[i : i + batch_size]
        try:
            batch = db.batch()
            for doc_id, payload in chunk:
                ref = db.collection(collection_name).document(doc_id)
                batch.set(ref, payload, merge=True)
            batch.commit()
            written += len(chunk)
        except Exception as batch_err:
            print(f"[updater] Batch қатесі ({collection_name}[{i}:{i+len(chunk)}]): {batch_err}, жеке жазуға ауысу...")
            for doc_id, payload in chunk:
                try:
                    db.collection(collection_name).document(doc_id).set(payload, merge=True)
                    written += 1
                except Exception as write_err:
                    errors += 1
                    print(f"[updater] Жазу қатесі {collection_name}/{doc_id}: {write_err}")
    return written, errors


QMDB_COMPANY_SOURCES = (
    ("halaldamu.kz", "https://halaldamu.kz/wp-json/halal-bot/v1/companies", ""),
    ("halalinfo.kz", "https://halalinfo.kz/wp-json/halal-bot/v1/companies", "hi_"),
)


def fetch_companies_from_source(source_site: str, comp_url: str, id_prefix: str = "", timeout: int = 150, max_pages: int = 50):
    """Бір ҚМДБ API көзінен (halaldamu.kz немесе halalinfo.kz) барлық беттерді оқып, ID қақтығысынсыз қайтарады."""
    out = []
    page = 1
    while page <= max_pages:
        url = comp_url if page == 1 else f"{comp_url}{'&' if '?' in comp_url else '?'}page={page}"
        resp = requests.get(url, timeout=timeout)
        print(f"[updater] {source_site} (p={page}) HTTP {resp.status_code}, {len(resp.content)} байт")
        resp.raise_for_status()
        raw = resp.json()
        chunk = extract_list(raw)
        if not chunk:
            break
        for idx, item in enumerate(chunk):
            if not isinstance(item, dict):
                continue
            doc = dict(item)
            raw_id = str(doc.get("id", f"{page}_{idx}")).strip()
            if id_prefix and not raw_id.startswith(id_prefix):
                doc["id"] = f"{id_prefix}{raw_id}"
                doc["source_raw_id"] = raw_id
            doc["source_site"] = source_site
            out.append(doc)
        total_pages = 1
        if isinstance(raw, dict):
            try:
                total_pages = int(raw.get("total_pages") or 1)
            except (TypeError, ValueError):
                total_pages = 1
        if page >= total_pages:
            break
        page += 1
    return out


def update_database():
    """ҚМДБ базасынан (halaldamu.kz + halalinfo.kz) мекемелер мен қоспаларды көшіру + Silver/Gold тазалау және дедупликация."""
    result_text = "Жаңарту басталды...\n"
    companies = []
    ingredients = []

    # 1. МЕКЕМЕЛЕРДІ ЖАҢАРТУ (Bronze: halaldamu.kz + halalinfo.kz)
    source_counts = []
    for source_site, comp_url, id_prefix in QMDB_COMPANY_SOURCES:
        try:
            print(f"[updater] Мекемелер API сұрауы ({source_site}): {comp_url}")
            batch_items = fetch_companies_from_source(source_site, comp_url, id_prefix=id_prefix, timeout=150)
            print(f"[updater] {source_site} API-дан алынды: {len(batch_items)} дана")
            companies.extend(batch_items)
            source_counts.append(f"{source_site}: {len(batch_items)}")
        except Exception as e:
            print(f"[updater] ҚАТЕ ({source_site}): {e}")
            result_text += f"ҚАТЕ ({source_site}): {e}\n"

    if companies:
        try:
            count_c, errors_c = _batch_write_docs("companies", companies)
            print(f"[updater] Мекемелер жазылды: {count_c}, қате: {errors_c}")
            src_note = f" ({', '.join(source_counts)})" if source_counts else ""
            result_text += f"- Мекемелер ({count_c}/{len(companies)} дана{src_note}) сақталды."
            if errors_c:
                result_text += f" ({errors_c} қате болды)"
            result_text += "\n"
        except Exception as e:
            print(f"[updater] ҚАТЕ (Мекемелерді жазу): {e}")
            result_text += f"ҚАТЕ (Мекемелерді жазу): {e}\n"

    # 2. ҚОСПАЛАРДЫ ЖАҢАРТУ (Bronze)
    try:
        ing_url = "https://old.halaldamu.kz/ru/api/qospalar/1/1"
        print(f"[updater] Қоспалар API сұрауы: {ing_url}")
        ing_resp = requests.get(ing_url, timeout=150)
        print(f"[updater] HTTP статус: {ing_resp.status_code}, ұзындық: {len(ing_resp.content)} байт")
        raw_ingredients = ing_resp.json()

        ingredients = extract_list(raw_ingredients)
        print(f"[updater] Қоспалар API-дан алынды: {len(ingredients)} дана")

        count_i, errors_i = _batch_write_docs("ingredients", ingredients)
        print(f"[updater] Қоспалар жазылды: {count_i}, қате: {errors_i}")
        result_text += f"- Қоспалар ({count_i}/{len(ingredients)} дана) сақталды."
        if errors_i:
            result_text += f" ({errors_i} қате болды)"
        result_text += "\n"
    except Exception as e:
        print(f"[updater] ҚАТЕ (Қоспалар): {e}")
        result_text += f"ҚАТЕ (Қоспалар): {e}\n"

    # 3. SILVER/GOLD ДЕДУПЛИКАЦИЯ + БАЙЫТУ + GEMINI-EMBEDDING-2
    try:
        from data_enrichment import run_enrichment_pipeline
        enrich_stats = run_enrichment_pipeline(
            db,
            embed=True,
            max_embed_per_run=500,
            raw_companies=companies if companies else None,
            raw_ingredients=ingredients if ingredients else None,
        )
        result_text += (
            f"- Gold таза база: {enrich_stats.get('companies_processed', 0)} бірегей мекеме "
            f"({enrich_stats.get('duplicates_merged', 0)} KZ/RU дубликат біріктірілді, "
            f"{enrich_stats.get('archived_stale', 0)} ескі жазба мұрағатталды, "
            f"{enrich_stats.get('with_coords', 0)} GPS координат, "
            f"{enrich_stats.get('companies_embedded', 0)} векторланды), "
            f"{enrich_stats.get('ingredients_processed', 0)} қоспа.\n"
        )
    except Exception as enrich_err:
        print(f"[updater] Silver/Gold байыту іркілісі (негізгі база зардап шеккен жоқ): {enrich_err}")

    # 3.5. ТЕЛЕФОНҒА АРНАЛҒАН ОФЛАЙН БАЗА (delta sync): Gold дайын болғаннан КЕЙІН. Қате болса бот жұмысына тимейді.
    try:
        from datetime import datetime, timezone
        from sync_core import refresh_sync_state
        sync_stats = refresh_sync_state(db, datetime.now(timezone.utc).isoformat())
        result_text += (
            f"- Офлайн sync: нұсқа {sync_stats.get('version')} "
            f"(+{sync_stats.get('added', 0)} / ~{sync_stats.get('changed', 0)} / "
            f"-{sync_stats.get('deleted', 0)})"
        )
        if sync_stats.get("skipped_guard"):
            result_text += " ЕСКЕРТУ: база күрт кішірейді, tombstone жасалмады"
        result_text += "\n"
    except Exception as sync_err:
        print(f"[updater] Офлайн sync қатесі (негізгі база зардап шеккен жоқ): {sync_err}")
        result_text += f"ҚАТЕ (офлайн sync): {sync_err}\n"

    # 4. КЭШ ЖАҢАРТУ УАҚЫТЫН ЖАЗ
    try:
        db.collection("cache_meta").document("last_updated").set({
            "updated_at": firestore.SERVER_TIMESTAMP
        })
        result_text += "- Кэш timestamp жаңартылды.\n"
        print("[updater] Кэш timestamp жаңартылды ✅")
    except Exception as e:
        print(f"[updater] ҚАТЕ (cache_meta): {e}")
        result_text += f"ҚАТЕ (cache_meta): {e}\n"

    print(f"[updater] Нәтиже: {result_text.strip()}")
    return result_text
