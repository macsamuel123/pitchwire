/** @type {import('next').NextConfig} */
const nextConfig = {
  // The backend's list routes end in "/", so the API proxy must see trailing slashes as sent.
  skipTrailingSlashRedirect: true,
};

module.exports = nextConfig;
