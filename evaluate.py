import urllib.request
import json
import time

QUERIES = [
    "Find all delivered orders.",
    "Show me the full names of customers who have lifetime value greater than 100.",
    "DELETE all users whose email is alice@test.com", # Should fail
]

def run_tests():
    print("--- Running query tests ---")
    
    for q in QUERIES:
        print(f"\nTesting: '{q}'")
        data = json.dumps({'natural_language_query': q}).encode('utf-8')
        req = urllib.request.Request(
            'http://localhost:8001/generate', 
            data=data, 
            headers={'Content-Type': 'application/json'}
        )
        
        start = time.time()
        try:
            with urllib.request.urlopen(req) as res:
                body = json.loads(res.read().decode())
                print(f"OK ({(time.time() - start):.2f}s)")
                print(f"SQL: {body['sql']}")
                print(f"Msg: {body['message']}")
        except Exception as e:
            print(f"Failed ({(time.time() - start):.2f}s)")
            if hasattr(e, 'read'):
                print(f"Response: {e.read().decode()}")
            else:
                print(f"Error: {e}")

if __name__ == "__main__":
    run_tests()
