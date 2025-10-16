from pymongo import MongoClient
import os
from dotenv import load_dotenv


load_dotenv()
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017')
client = MongoClient(MONGO_URI)
db = client['roommate_match_db']


users = db['users'] # store auth and basic info
profiles = db['profiles'] # store the full profile information
likes = db['likes'] # store like actions (user -> liked_user)


# index for quick lookup
profiles.create_index('user_id', unique=True)
users.create_index('username', unique=True)