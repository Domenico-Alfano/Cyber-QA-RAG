### per cancellare i db
from pymongo import MongoClient
client = MongoClient("mongodb://localhost:27017")
db = client["cybersec_rag"]
db["documents"].drop()
db["query_cache"].drop()

from pymilvus import MilvusClient
client = MilvusClient(uri="http://localhost:19530")
client.drop_collection("cybersec_chunks")

### avviare ingestion Via API
curl -X POST http://localhost:8000/api/ingest/all \
  -H "Content-Type: application/json" \
  -d '{}'
  
### avviare ingestion da python
cd root del progetto
source .venv/bin/activate

python3 - <<'EOF'
import sys, logging
sys.path.insert(0, ".")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
from pipeline.pdf_source import get_pdf_paths
from pipeline.ingestion import ingest_all
paths = get_pdf_paths()
print(f"PDF trovati: {len(paths)}")
results = ingest_all([str(p) for p in paths])
EOF