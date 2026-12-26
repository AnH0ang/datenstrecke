# The images of the production stack, and their names. CI builds and publishes what is listed here,
# and docker-compose.yml runs it.
#
#   just images                                         builds all of them for this machine, tagged local
#   DATENSTRECKE_VERSION=local docker compose up -d     runs the production stack from that build

# The tag of a build on this machine. CI sets its own tags.
variable "TAG" {
  default = "local"
}

# Separated by commas. Empty means the platform of this machine.
variable "PLATFORMS" {
  default = ""
}

group "default" {
  targets = ["server", "proxy", "mlflow"]
}

# docker/metadata-action fills this in with the labels of a build in CI.
target "docker-metadata-action" {}

# One target per image, named after it: docker/<name>/Dockerfile becomes datenstrecke-<name>.
target "image" {
  name       = image.name
  inherits   = ["docker-metadata-action"]
  context    = "."
  dockerfile = "docker/${image.name}/Dockerfile"
  platforms  = PLATFORMS == "" ? [] : split(",", PLATFORMS)
  tags       = ["ghcr.io/anh0ang/datenstrecke-${image.name}:${TAG}"]
  labels = {
    "org.opencontainers.image.title"       = "datenstrecke-${image.name}"
    "org.opencontainers.image.description" = image.description
  }
  matrix = {
    image = [
      { name = "server", description = "The API server and the Temporal workers of datenstrecke" },
      { name = "proxy", description = "Caddy with the Studio of datenstrecke built in" },
      { name = "mlflow", description = "MLflow with the Postgres driver, as datenstrecke runs it" },
    ]
  }
}
