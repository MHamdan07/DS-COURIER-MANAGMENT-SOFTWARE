# =============================================================================
# Momentum Logistics ERP 2.0 — Frontend Dockerfile
# Multi-stage build: Node.js Vite compiler -> Nginx Alpine static web server
# =============================================================================

# Stage 1: Build Frontend SPA
FROM node:22-slim AS builder

WORKDIR /app

# Accept Vite runtime variables as build-time arguments
ARG VITE_SUPABASE_URL
ARG VITE_SUPABASE_ANON_KEY
ARG VITE_API_BASE
ARG VITE_SITE_URL

# Export build args to environment for Vite
ENV VITE_SUPABASE_URL=$VITE_SUPABASE_URL \
    VITE_SUPABASE_ANON_KEY=$VITE_SUPABASE_ANON_KEY \
    VITE_API_BASE=$VITE_API_BASE \
    VITE_SITE_URL=$VITE_SITE_URL

# Install dependencies
COPY package.json package-lock.json .npmrc* ./
RUN npm ci

# Copy application source
COPY . .

# Build production bundle
RUN npm run build

# Stage 2: Serve with Nginx Alpine
FROM nginx:1.27-alpine

# Remove default nginx welcome page
RUN rm -rf /usr/share/nginx/html/*

# Copy custom Nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy compiled static assets from builder stage
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/healthz || exit 1

CMD ["nginx", "-g", "daemon off;"]
