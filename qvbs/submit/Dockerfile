# The QVBS submission helper (scripts/submit_server.py; DESIGN.md, "Submission helper"): the pinned Storm image of the
# other QVBS scripts plus the scripts, schemas and website, so that the helper runs Storm itself (QVBS_STORM_DIRECT).
# Build from the repository root (the build context is the qvbs/ folder; qvbs/.dockerignore leaves out the models):
#   docker build -t qvbs-submit -f qvbs/submit/Dockerfile qvbs
# Run it in the top folder of a clone of the repository (or in an empty folder, for an email) and open
# http://localhost:8080 (see submit/README.md):
#   docker run --rm -p 127.0.0.1:8080:8080 -v "$PWD:/work" qvbs-submit
# The maintainers publish it on Docker Hub as chickenpowerrr/qvbs-submit with scripts/publish_submit_image.py.
FROM movesrwth/stormpy:2.0.0
# The name under which the image is published, recorded in run files (QVBS_IMAGE below).
ARG IMAGE_NAME=qvbs-submit
COPY scripts/requirements.txt /opt/qvbs/scripts/requirements.txt
RUN python3 -m pip install --no-cache-dir -r /opt/qvbs/scripts/requirements.txt numpy==2.3.4 scipy==1.16.3
COPY schema /opt/qvbs/schema
COPY scripts /opt/qvbs/scripts
COPY site /opt/qvbs/site
COPY submit /opt/qvbs/submit
COPY index.html regression.html groups.json cpu-data.json presets.json VERSION /opt/qvbs/
# The scripts run Storm directly instead of in a container, and record this image in run files and conversions.
ENV QVBS_STORM_DIRECT=1 QVBS_IMAGE="${IMAGE_NAME} (based on movesrwth/stormpy:2.0.0)"
EXPOSE 8080
WORKDIR /work
CMD ["python3", "/opt/qvbs/scripts/submit_server.py", "--work", "/work", "--host", "0.0.0.0", "--port", "8080"]
