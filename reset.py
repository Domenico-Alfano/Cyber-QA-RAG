from pymongo import MongoClient
client = MongoClient("mongodb://localhost:27017")
db = client["cybersec_rag"]
db["documents"].drop()
db["query_cache"].drop()
from pymilvus import MilvusClient
client = MilvusClient(uri="http://localhost:19530")
client.drop_collection("cybersec_chunks")