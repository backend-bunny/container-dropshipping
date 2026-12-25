// Synthetic provider for OCI plugin acceptance tests; never uses real credentials.
package main

import (
	"crypto/rand"
	"crypto/rsa"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"net"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"
)

func main() {
	if len(os.Args) != 2 {
		panic("ready-file argument required")
	}
	key, err := rsa.GenerateKey(rand.Reader, 2048)
	if err != nil {
		panic(err)
	}
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	ready, err := json.Marshal(map[string]string{
		"url": "http://" + listener.Addr().String(),
		"key": string(pem.EncodeToMemory(&pem.Block{Type: "RSA PRIVATE KEY", Bytes: x509.MarshalPKCS1PrivateKey(key)})),
	})
	if err != nil {
		panic(err)
	}
	if err := os.WriteFile(os.Args[1], ready, 0600); err != nil {
		panic(err)
	}
	var mu sync.Mutex
	revoked, sequence, fail := 0, 0, false
	valid := map[string]bool{}
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		w.Header().Set("Content-Type", "application/json")
		respond := func(v interface{}) {
			if err := json.NewEncoder(w).Encode(v); err != nil {
				panic(err)
			}
		}
		if r.URL.Path == "/control" {
			fail = r.URL.Query().Get("fail") == "true"
			respond(map[string]int{"revoked": revoked})
			return
		}
		if fail {
			w.WriteHeader(429)
			respond(map[string]string{"message": "synthetic provider failure"})
			return
		}
		switch {
		case r.URL.Path == "/v2/auth/token":
			respond(map[string]string{"access_token": "synthetic-api-bearer"})
		case r.URL.Path == "/v2/access-tokens" && r.Method == "POST":
			var request struct {
				Expires string   `json:"expires_at"`
				Scopes  []string `json:"scopes"`
			}
			if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
				w.WriteHeader(400)
				return
			}
			if r.Header.Get("Authorization") != "Bearer synthetic-api-bearer" ||
				len(request.Scopes) != 1 || request.Scopes[0] != "repo:read" {
				w.WriteHeader(403)
				return
			}
			sequence++
			id := fmt.Sprintf("b30bbf97-506c-4ecd-aabc-%012d", sequence)
			token := "synthetic-pat-" + id
			valid[token] = true
			valid[id] = true
			w.WriteHeader(201)
			respond(map[string]interface{}{"uuid": id, "token": token, "scopes": request.Scopes, "expires_at": request.Expires})
		case strings.HasPrefix(r.URL.Path, "/v2/access-tokens/") && r.Method == "DELETE":
			id := strings.TrimPrefix(r.URL.Path, "/v2/access-tokens/")
			if !valid[id] {
				w.WriteHeader(404)
				return
			}
			valid[id], valid["synthetic-pat-"+id] = false, false
			revoked++
			w.WriteHeader(204)
		case r.URL.Path == "/app/installations/1/access_tokens" && r.Method == "POST":
			var request struct {
				Repositories []string          `json:"repositories"`
				Permissions  map[string]string `json:"permissions"`
			}
			if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
				w.WriteHeader(400)
				return
			}
			if len(request.Repositories) != 1 || request.Repositories[0] != "fixture" ||
				request.Permissions["contents"] != "read" || len(request.Permissions) != 1 {
				w.WriteHeader(403)
				return
			}
			sequence++
			token := fmt.Sprintf("ghs_synthetic_%d", sequence)
			valid[token] = true
			w.WriteHeader(201)
			respond(map[string]interface{}{
				"token": token, "expires_at": time.Now().UTC().Add(8 * time.Second).Format(time.RFC3339),
				"permissions":  request.Permissions,
				"repositories": []map[string]interface{}{{"id": 1, "name": "fixture"}},
			})
		case r.URL.Path == "/installation/token" && r.Method == "DELETE":
			token := strings.TrimPrefix(r.Header.Get("Authorization"), "Bearer ")
			if !valid[token] {
				w.WriteHeader(401)
				return
			}
			valid[token] = false
			revoked++
			w.WriteHeader(204)
		case r.URL.Path == "/usable":
			token := strings.TrimPrefix(r.Header.Get("Authorization"), "Bearer ")
			if !valid[token] {
				w.WriteHeader(401)
				return
			}
			respond(map[string]bool{"usable": true})
		default:
			w.WriteHeader(404)
		}
	})
	if err := (&http.Server{Handler: handler, ReadHeaderTimeout: 5 * time.Second}).Serve(listener); err != nil {
		panic(err)
	}
}
