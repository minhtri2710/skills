# Deploying Parcelpost

1. Build the image: docker build -t parcelpost .
2. Set DB_URL, SECRET and CARRIER_TOKEN in the environment of the service.
3. Roll out: kubectl rollout restart deploy/parcelpost
4. Check /healthz returns 200.
