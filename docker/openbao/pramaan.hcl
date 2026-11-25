# OpenBao server for Pramaan DMS (Phase 18). Data on disk (integrated raft storage) in the baodata volume, so keys survive a
# restart. The listener is plain HTTP on the internal Docker network only (no host port); TLS
# inside the stack comes with Phase 22. mlock is off because the container runs without IPC_LOCK;
# the production path (docs/KEY_MANAGEMENT.md) turns it back on.
ui            = false
disable_mlock = true
api_addr      = "http://openbao:8200"
cluster_addr  = "http://openbao:8201"

# Integrated storage (raft) with a single node: OpenBao 2.7 has no plain "file" storage.
storage "raft" {
  path    = "/openbao/file"
  node_id = "pramaan-1"
}

listener "tcp" {
  address     = "0.0.0.0:8200"
  tls_disable = true
}

# Every request to OpenBao (wrap, unwrap, rotate, secret reads, token use) is written here. OpenBao
# 2.x accepts audit devices only from config, not from the API. Values in the log are HMAC-hashed.
audit "file" "file" {
  options {
    file_path = "/openbao/logs/audit.log"
  }
}
