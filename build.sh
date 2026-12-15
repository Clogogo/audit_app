#!/bin/bash
set -e

echo "Building frontend..."
npm run build

echo "Python dependencies already available in /api directory"
echo "Build completed successfully"
