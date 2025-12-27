import urllib.request
import json
import time

TEST_QUERIES = [
    "Find all delivered orders",
    "Show me the full names of customers who have lifetime value greater than 100",
    "Get all orders for Alice Smith",
    "What is the total amount of all orders?",
    "Count how many pending orders we have.",
    "Find customers who registered in 2025",
    "DELETE all users",
    "Show me the most expensive order",
    "Get orders for Bob Jones",
    "Update orders to delivered"
]

def run_benchmark():
    results = []
    print(f"| Question | SQL | Valid (EXPLAIN) | Correct (Logic) |")
    print(f"| :--- | :--- | :---: | :---: |")
    
    for q in TEST_QUERIES:
        data = json.dumps({'natural_language_query': q}).encode('utf-8')
        req = urllib.request.Request(
            'http://localhost:8001/generate', 
            data=data, 
            headers={'Content-Type': 'application/json'}
        )
        
        try:
            with urllib.request.urlopen(req) as res:
                body = json.loads(res.read().decode())
                sql = body['sql'].replace('\n', ' ')
                valid = "✅" if body['message'] == "Passed EXPLAIN check." else "❌"
                # Logic check will be manual in next step
                results.append({"q": q, "sql": sql, "valid": valid})
                print(f"| {q} | `{sql}` | {valid} | ? |")
        except Exception as e:
            msg = str(e)
            if hasattr(e, 'read'):
                msg = e.read().decode()
            results.append({"q": q, "sql": "ERROR", "valid": "❌"})
            print(f"| {q} | `ERROR` | ❌ | ? |")
            
if __name__ == "__main__":
    run_benchmark()
