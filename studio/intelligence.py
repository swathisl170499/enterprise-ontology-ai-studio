"""Inspectable AI, ML and automation metadata plus local template retrieval."""
from sklearn.feature_extraction.text import TfidfVectorizer
from . import store

CAPABILITIES = {
    "ml_models":[{"id":"isolation-forest-synthetic-v1","kind":"IsolationForest",
       "output":"anomaly score","training":"Independent synthetic baseline",
       "supported_types":["Claim","Invoice","Project"]}],
    "ai_services":[{"id":"template-search-v1","kind":"TF-IDF retrieval",
       "input":"Business scenario description","output":"Ranked existing templates"}],
    "workflows":[{"id":"review-v1","steps":["Validate dataset","Evaluate rules",
       "Score anomalies","Collect evidence","Human review"],"action":"Record review decision"}]
}

def suggest(text):
    scenarios = store.list_items("scenarios")
    if not scenarios: return []
    docs = [" ".join([s["name"],s["description"],s["entity_type"],
                      *[r["description"] for r in s["rules"]]]) for s in scenarios]
    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform(docs)
    scores = (matrix @ vectorizer.transform([text]).T).toarray().ravel()
    ranked = sorted(zip(scenarios,scores),key=lambda item:-item[1])
    return [{"id":s["id"],"name":s["name"],"similarity":round(float(score),4)}
            for s,score in ranked[:3] if score > 0]
