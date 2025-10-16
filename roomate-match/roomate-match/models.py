# models.py
from database import profiles, users
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Convert a profile dictionary to a text string for vectorization
def profile_to_text(profile):
    parts = []
    if not profile:
        return ""
    if 'about' in profile and profile['about']:
        parts.append(profile['about'])
    if 'location' in profile and profile['location']:
        parts.append(profile['location'])
    if 'budget' in profile and profile['budget']:
        parts.append(str(profile['budget']))
    if 'cleanliness' in profile and profile['cleanliness']:
        parts.append(profile['cleanliness'])
    if 'sleep_schedule' in profile and profile['sleep_schedule']:
        parts.append(profile['sleep_schedule'])
    if 'study_habits' in profile and profile['study_habits']:
        parts.append(profile['study_habits'])
    if 'languages' in profile and profile['languages']:
        parts.extend(profile['languages'])
    return " ".join(parts)


# Find top roommate matches for a given user
def find_matches_for_user(user_id, top_k=5):
    # fetch all profiles
    all_profiles = list(profiles.find({}))
    if not all_profiles:
        return []

    # separate target user
    target_profile = None
    for p in all_profiles:
        if p.get('user_id') == user_id:
            target_profile = p
            break

    if not target_profile:
        return []

    # build text corpus
    texts = [profile_to_text(p) for p in all_profiles]
    vectorizer = TfidfVectorizer(stop_words='english')
    X = vectorizer.fit_transform(texts)

    # similarity matrix
    sim = cosine_similarity(X)

    # index of target profile
    target_index = [i for i, p in enumerate(all_profiles) if p.get('user_id') == user_id][0]
    sims = list(enumerate(sim[target_index]))

    # sort by similarity (exclude self)
    sims = sorted(sims, key=lambda x: x[1], reverse=True)
    results = []
    for idx, score in sims:
        if idx == target_index:
            continue
        other_profile = all_profiles[idx]
        u = users.find_one({'user_id': other_profile['user_id']})
        results.append({
            'user_id': other_profile['user_id'],
            'username': u['username'] if u else 'Unknown',
            'profile': other_profile,
            'score': round(float(score), 2)
        })
        if len(results) >= top_k:
            break

    return results
