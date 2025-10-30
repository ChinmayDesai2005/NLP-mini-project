from flask import Blueprint, request
from datetime import datetime, timedelta
from spacy.matcher import PhraseMatcher
from elasticsearch import Elasticsearch
import dateparser
import spacy
import json
from extensions import socketio 
import os

ELASTIC_SEARCH_HOST = os.getenv('ELASTIC_SEARCH_HOST')

es = Elasticsearch('http://mongo.chinmaydesai.xyz:9200')
print("Connected to ElasticSearch\t", es.ping())

INDEX_NAME = "unverified_posts"

search = Blueprint("search", __name__)

print("Loading NLP...")
nlp = spacy.load("en_core_web_lg")
print("Loaded!")

disaster_keywords = {
    "natural_disasters": [
        "earthquake", "flood", "tsunami", "landslide", "avalanche", 
        "hurricane", "typhoon", "cyclone", "tornado", "storm", 
        "wildfire", "forest fire", "drought", "volcano", "eruption"
    ],
    "man_made_disasters": [
        "explosion", "fire", "chemical spill", "gas leak", 
        "building collapse", "pollution", "oil spill", 
        "plane crash", "train derailment", "car crash"
    ],
    "violence_and_security": [
        "shooting", "attack", "terrorist", "riot", "protest", 
        "bomb", "hostage", "war", "gunfire", "looting", 
        "explosion", "armed"
    ],
    "health_disasters": [
        "pandemic", "epidemic", "outbreak", "infection", 
        "disease", "quarantine", "virus", "vaccine", 
        "contamination", "poisoning"
    ],
    "infrastructure_disasters": [
        "power outage", "blackout", "bridge collapse", 
        "roadblock", "traffic", "closure", "train derailment"
    ]
}
matcher = PhraseMatcher(nlp.vocab)
disasters = []
for keyword in disaster_keywords:
    disasters += disaster_keywords[keyword]
patterns = [nlp.make_doc(text) for text in disasters] 
matcher.add("DISASTER", None, *patterns)


def build_date_range_filter(start_date, end_date=None):
    if not start_date:
        return None

    date_filter = {"range": {"date": {}}}
    date_filter["range"]["date"]["gte"] = start_date.strftime("%Y-%m-%d")

    if end_date:
        date_filter["range"]["date"]["lte"] = end_date.strftime("%Y-%m-%d")

    return date_filter


def detect_priority(phrase):
    priority_keywords = {
    "high": [
        "high", "emergency", "urgent", "sos", "critical", "immediate", "life-threatening",
        "evacuate", "high alert", "rescue", "catastrophic"
    ],
    "medium": [
        "medium", "important", "warning", "caution", "alert", "moderate", "significant",
        "serious", "needs attention"
    ],
    "low": [
        "low", "update", "minor", "low priority", "routine", "informational",
        "no immediate danger"
    ]
}
    phrase_lower = phrase.lower()
    
    if any(keyword in phrase_lower for keyword in priority_keywords["high"]):
        return "high"
    
    elif any(keyword in phrase_lower for keyword in priority_keywords["medium"]):
        return "medium"
    
    elif any(keyword in phrase_lower for keyword in priority_keywords["low"]):
        return "low"
    
    else:
        return None


def detect_disasters(doc):
    lemmatized_doc = []
    for token in doc:
        lemmatized_doc.append(token.lemma_)

    lemmatized_doc = nlp.make_doc(" ".join(lemmatized_doc))

    matches = matcher(lemmatized_doc)

    for match_id, start, end in matches:
        span = lemmatized_doc[start:end]
        return span.text
    
    return None


def preprocess_query(query, entities):
    
    
    doc = nlp(query.lower())
    entities['disaster_type'] = detect_disasters(doc)
    entities['priority'] = detect_priority(query.lower())


    for ent in doc.ents:
        # Location
        if ent.label_ == "GPE":
            entities["location"] = ent.text

        # Date
        elif ent.label_ == "DATE":
            parsed_date = parse_date_range(ent.text)
            if parsed_date:
                entities["date"] = parsed_date

    if "recent" in query.lower():
        entities["date"] = (datetime.now(), None)

    return entities


def parse_date_range(phrase):
    today = datetime.now()
    start_date, end_date = None, None

    if "last week" in phrase:
        start_date = today - timedelta(days=today.weekday() + 7)
        end_date = start_date + timedelta(days=6)
    elif "this week" in phrase:
        start_date = today - timedelta(days=today.weekday())
        end_date = min(start_date + timedelta(days=6), today)  # Restrict end_date to today
    elif "past week" in phrase:
        start_date = today - timedelta(days=7)
        end_date = today
    elif "last month" in phrase:
        start_of_this_month = today.replace(day=1)
        end_of_last_month = start_of_this_month - timedelta(days=1)
        start_date = end_of_last_month.replace(day=1)
        end_date = end_of_last_month
    elif "this month" in phrase:
        start_date = today.replace(day=1)
        end_date = today
    elif "past month" in phrase:
        start_date = today - timedelta(days=30)
        end_date = today
    elif "last year" in phrase:
        start_date = today.replace(year=today.year - 1, month=1, day=1)
        end_date = today.replace(year=today.year - 1, month=12, day=31)
    elif "this year" in phrase:
        start_date = today.replace(month=1, day=1)
        end_date = today
    elif "yesterday" in phrase:
        start_date = today - timedelta(days=1)
        end_date = start_date
    elif "last weekend" in phrase:
        last_saturday = today - timedelta(days=today.weekday() + 2)
        last_sunday = last_saturday + timedelta(days=1)
        start_date = last_saturday
        end_date = last_sunday
    elif "this weekend" in phrase:
        last_saturday = today - timedelta(days=today.weekday() + 2)
        last_sunday = last_saturday + timedelta(days=1)
        start_date = last_saturday if last_saturday <= today else None
        end_date = last_sunday if last_sunday <= today else None
    elif "last quarter" in phrase:
        current_quarter = (today.month - 1) // 3 + 1
        start_month = 3 * (current_quarter - 2) + 1
        end_month = start_month + 2
        if start_month <= 0:
            start_month += 12
            end_month += 12
            year = today.year - 1
        else:
            year = today.year
        start_date = datetime(year, start_month, 1)
        end_date = datetime(year, end_month, 1) + timedelta(days=-1)
    elif "past 7 days" in phrase:
        start_date = today - timedelta(days=7)
        end_date = today
    elif "past 30 days" in phrase:
        start_date = today - timedelta(days=30)
        end_date = today
    elif "last 15 days" in phrase:
        start_date = today - timedelta(days=15)
        end_date = today
    elif "last 2 weeks" in phrase:
        start_date = today - timedelta(days=14)
        end_date = today
    elif "last 3 weeks" in phrase:
        start_date = today - timedelta(days=21)
        end_date = today
    else:
        months = [
            "january", "february", "march", "april", "may", "june",
            "july", "august", "september", "october", "november", "december"
        ]
        for i, month in enumerate(months, start=1):
            if f"last {month}" in phrase.lower():
                year = today.year - 1 if today.month <= i else today.year
                start_date = datetime(year, i, 1)
                if i == 12:  # December
                    end_date = datetime(year, 12, 31)
                else:
                    end_date = datetime(year, i + 1, 1) - timedelta(days=1)
                break

    return (start_date, end_date)



def build_es_query(entities):
    query = {"bool": {"must": [], "filter": []}}

    if entities['query']:
        query["bool"]["must"].append({"match": {"post_body": entities['query']}})

    if entities['disaster_type']:
        query["bool"]["must"].append({"match": {"disaster_type": entities['disaster_type']}})
    
    if entities['location']:
        query["bool"]["must"].append({"match_phrase": {"location": entities['location']}})
    
    if entities['priority']:
        query["bool"]["must"].append({"match_phrase": {"priority": entities['priority']}})

    if entities['source']:
        query["bool"]["must"].append({"match": {"source": entities['source']}})

    if entities['date']:
        print(entities['date'])
        start_date, end_date = entities['date']
        query["bool"]["filter"].append({
            "range": {
                "date": {
                    "gte": start_date,
                    "lte": end_date
                }
            }
        })
    
    return {"query": query, "sort": [
        {
            "_script": {
                "type": "number",
                "script": {
                    "source": """
                        if (doc['source.keyword'].value == 'RSS') {
                            return 0;
                        } else if (doc['source.keyword'].value == 'Twitter') {
                            return 1;
                        } else {
                            return 2;
                        }
                    """,
                    "lang": "painless"
                },
                "order": "asc"
            }
        }
    ], "size": 1000}


def search_elastic_db(es, index, query):
    response = es.search(index=index, body=query)
    return response["hits"]["hits"]


@search.route("/")
def index():
    return "Elastic search pipeline"

@search.post("/elastic")
def elasticSearch():
    entities = {
        "query": None,
        "disaster_type": None,
        "location": None,
        "date": None,
        "priority": None,
        "source": None
    }

    query_string = request.form.get('query')
    nlp_flag = request.form.get('nlp', 'true').lower() != 'false'

    if not nlp_flag:
        # Manual input
        disaster_type = request.form.get('disaster_type')
        location = request.form.get('location')
        date_str = request.form.get('date')
        source = request.form.get('source')
        priority = request.form.get('priority')

        # Parse date safely
        start_date, end_date = None, None
        if date_str:
            parsed = dateparser.parse(date_str)
            if parsed:
                start_date = parsed
        entities.update({
            "query": query_string,
            "disaster_type": disaster_type,
            "location": location,
            "date": (start_date, end_date) if start_date else None,
            "priority": priority,
            "source": source
        })
    else:
        # NLP processing
        entities = preprocess_query(query_string, entities)

    # Build Elasticsearch query
    es_query = {"query": {"bool": {"must": [], "filter": []}}}
    must_clauses = es_query["query"]["bool"]["must"]
    filter_clauses = es_query["query"]["bool"]["filter"]

    # Query text
    if entities['query']:
        must_clauses.append({"match": {"post_body": entities['query']}})

    # Disaster type
    if entities.get('disaster_type'):
        must_clauses.append({"match": {"disaster_type": entities['disaster_type']}})

    # Location
    if entities.get('location'):
        must_clauses.append({"match_phrase": {"location": entities['location']}})

    # Priority (only if field exists in mapping)
    if entities.get('priority'):
        must_clauses.append({"match_phrase": {"priority": entities['priority']}})


    # Source
    if entities.get('source'):
        must_clauses.append({"match": {"source": entities['source']}})

    # Date range filter
    if entities.get('date'):
        start_date, end_date = entities['date']
        if start_date:
            range_filter = {"range": {"date": {"gte": start_date.isoformat()}}}
            if end_date:
                range_filter["range"]["date"]["lte"] = end_date.isoformat()
            filter_clauses.append(range_filter)


    # Sorting by source
    final_query = {
        "query": es_query["query"],
        # "sort": [
        #     {
        #         "_script": {
        #             "type": "number",
        #             "script": {
        #                 "source": """
        #                     if (doc['source.keyword'].value == 'RSS') { return 0; }
        #                     else if (doc['source.keyword'].value == 'Twitter') { return 1; }
        #                     else { return 2; }
        #                 """,
        #                 "lang": "painless"
        #             },
        #             "order": "asc"
        #         }
        #     }
        # ],
        # "size": 1000
    }

    # Execute search
    results = search_elastic_db(es, INDEX_NAME, final_query)

    # Format date for response
    if entities.get('date'):
        start_date, end_date = entities['date']
        entities['date'] = " to ".join(
            d.strftime("%d-%m-%Y") for d in [start_date, end_date] if d
        )

    # Add objId to each result
    for result in results:
        result['_source']['objId'] = result['_id']

    return {"parameters": entities, "results": [r['_source'] for r in results]}

@search.get("/autocomplete")
def esautocomplete():
    query = request.args.get('query')
    baseQuery ={
        "_source": [],
        "size": 0,
        "min_score": 0.5,
        "query": {
            "bool": {
                "must": [
                    {
                        "match_phrase_prefix": {
                            "post_body": {
                                "query": "{}".format(query)
                            }
                        }
                    }
                ],
                "filter": [],
                "should": [],
                "must_not": []
            }
        },
        "aggs": {
            "auto_complete": {
                "terms": {
                    "field": "post_body.keyword",
                    "order": {
                        "_count": "desc"
                    },
                    "size": 25
                }
            }
        }
    }

    print(baseQuery)
    res = es.search(index=INDEX_NAME, body=baseQuery)
    return dict(res)

@search.post("/add-post")
def addPost():
    try:
        template = {
            "post_id": "",           # keyword
            "post_title": "",        # text
            "post_body": "",         # text
            "post_body_full": "",    # text
            "date": None,            # date
            "createdAt": None,       # date
            "likes": 0,              # integer
            "retweets": 0,           # integer
            "post_image_url": "",    # keyword
            "post_image_b64": "",    # text
            "location": "",          # text
            "url": "",               # keyword
            "disaster_type": "",     # keyword
            "source": "",            # keyword
            "priority": "",          # keyword
        }

        data = request.json
        for key in data.keys():
            template[key] = data[key]

        print(template)

        es.index(index=INDEX_NAME, document=dict(template))

        socketio.emit('new_post', {"new_post": "New post added, please reload."})

        return {"onload": "Successful"}
    except Exception as e:
        print(e)
        return {"error": "something went wrong"}

@search.post("/remove-post")
def removePost():
    try:
        objId = request.form.get("objId", "")
        if objId:
            response = es.delete(index=INDEX_NAME, id=objId)
            print(response)
        else:
            response = {"error": "No objId in form"}
        return {"success": json.dumps(response)}
    except Exception as e:
        print(e)
        return {"error": "Something went wrong"}
    
@search.get("/get-unverified-count")
def unverifiedCount():
    try:
        print(es.count(index=INDEX_NAME).get('count'))
        return {"count": es.count(index=INDEX_NAME).get('count')}
    except Exception as e:
        print(e)
        return {"error": "Couldn't get count"}

@search.post('/find-by-id')
def findByID():
    req = request.json
    print(req)
    received_id = req['id']
    print(received_id)
    try:
        response = es.count(index=INDEX_NAME, query={
        "match": {
          "post_id": received_id
        }
    })
        print(response['count'])
        return {"count": response['count']}
    except Exception as e:
        print(e)
        return {"error": "Couldn't get count"}