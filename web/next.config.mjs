const backend=(process.env.BACKEND_URL||'http://127.0.0.1:8000').replace(/\/+$/, '');
const config={
  devIndicators: false,
  async rewrites(){
    return [{source:'/api/:path*',destination:backend+'/api/:path*'}];
  }
};
export default config;
