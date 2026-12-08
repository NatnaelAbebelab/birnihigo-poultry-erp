# Birnihigo ERP demo image: official ERPNext v16 image + the OB Poultry app from this folder.
#
# Built by docker/compose.yaml (build context = repository root). Nothing is downloaded from
# GitHub at build time except the base image and the app's one Python build dependency.
ARG ERPNEXT_VERSION=v16.62.0
FROM frappe/erpnext:${ERPNEXT_VERSION}

USER frappe
WORKDIR /home/frappe/frappe-bench

COPY --chown=frappe:0 . apps/ob_poultry

# 1. Normalise Windows CRLF line endings (a Windows checkout with core.autocrlf=true has them).
# 2. Install the app into the bench's Python env (editable, like `bench get-app` does).
# 3. Expose the app's public folder to the baked asset directory the image serves from.
# 4. Register every app in sites/apps.txt (the configurator service rewrites this too).
RUN find apps/ob_poultry -type f \( -name '*.py' -o -name '*.json' -o -name '*.js' -o -name '*.txt' \
        -o -name '*.toml' -o -name '*.sh' -o -name '*.md' -o -name '*.html' \) -exec sed -i 's/\r$//' {} + \
    && rm -rf apps/ob_poultry/.git apps/ob_poultry/docker \
    && (env/bin/python -m pip --version >/dev/null 2>&1 || env/bin/python -m ensurepip) \
    && env/bin/python -m pip install --no-cache-dir --quiet -e apps/ob_poultry \
    && env/bin/python -c "import ob_poultry, sys; print('ob_poultry installed from', ob_poultry.__file__)" \
    && ln -sfn /home/frappe/frappe-bench/apps/ob_poultry/ob_poultry/public assets/ob_poultry \
    && ls -1 apps > sites/apps.txt \
    && cat sites/apps.txt
