terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.27"
    }
  }
}

# Connexion au cluster Kind local
provider "kubernetes" {
  config_path    = "~/.kube/config"
  config_context = "kind-anomaly-detection"
}

# Namespace dédié
resource "kubernetes_namespace" "anomaly" {
  metadata {
    name = "anomaly-detection"
  }
}

# Deployment — définit les pods qui font tourner l'API
resource "kubernetes_deployment" "api" {
  metadata {
    name      = "anomaly-api"
    namespace = kubernetes_namespace.anomaly.metadata[0].name
    labels = {
      app = "anomaly-api"
    }
  }

  spec {
    replicas = 2

    selector {
      match_labels = {
        app = "anomaly-api"
      }
    }

    template {
      metadata {
        labels = {
          app = "anomaly-api"
        }
      }

      spec {
        container {
          name              = "anomaly-api"
          image             = "log-anomaly-detection:latest"
          image_pull_policy = "Never"  # On utilise l'image locale Kind

          port {
            container_port = 8000
          }

          env {
            name  = "DB_PATH"
            value = "/data/logs.duckdb"
          }

          # Healthcheck Kubernetes — utilise notre endpoint /health
          liveness_probe {
            http_get {
              path = "/health"
              port = 8000
            }
            initial_delay_seconds = 10
            period_seconds        = 15
          }

          readiness_probe {
            http_get {
              path = "/health"
              port = 8000
            }
            initial_delay_seconds = 5
            period_seconds        = 10
          }

          # Montage du volume DuckDB
          volume_mount {
            name       = "duckdb-data"
            mount_path = "/data"
          }

          resources {
            limits = {
              memory = "512Mi"
              cpu    = "500m"
            }
            requests = {
              memory = "256Mi"
              cpu    = "250m"
            }
          }
        }

        # Volume qui pointe vers la base DuckDB sur la machine hôte
        volume {
          name = "duckdb-data"
          host_path {
            path = "/data/anomaly/processed"
            type = "Directory"
          }
        }
      }
    }
  }
}

# Service — expose l'API à l'intérieur du cluster
resource "kubernetes_service" "api" {
  metadata {
    name      = "anomaly-api-service"
    namespace = kubernetes_namespace.anomaly.metadata[0].name
  }

  spec {
    selector = {
      app = "anomaly-api"
    }

    port {
      port        = 80
      target_port = 8000
    }

    type = "ClusterIP"
  }
}
