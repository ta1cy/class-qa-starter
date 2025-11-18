# Deployment Guide

This guide will help you deploy the Class Q&A application to a public URL using Render.com (free tier available).

## Prerequisites

- GitHub account (you already have this)
- Render.com account (free signup at https://render.com)
- OpenAI API key (for AI features)

## Deployment Steps

### Option 1: Deploy to Render.com (Recommended - Free Tier Available)

1. **Push your code to GitHub** (if not done already):
   ```bash
   git add .
   git commit -m "Add deployment configuration"
   git push origin main
   ```

2. **Sign up for Render.com**:
   - Go to https://render.com
   - Sign up with your GitHub account

3. **Create a new Web Service**:
   - Click "New +" → "Web Service"
   - Connect your GitHub repository: `rqz123/class-qa-starter`
   - Render will auto-detect the configuration from `render.yaml`

4. **Configure Environment Variables**:
   - In the Render dashboard, go to "Environment" tab
   - Add: `OPENAI_API_KEY` = your OpenAI API key
   - (Optional) Add other environment variables as needed

5. **Deploy**:
   - Click "Create Web Service"
   - Render will automatically build and deploy your app
   - Wait for the build to complete (3-5 minutes)
   - Your app will be live at: `https://class-qa-starter.onrender.com` (or similar)

### Option 2: Deploy to Railway.app (Alternative - Free Tier Available)

1. **Push your code to GitHub** (if not done already)

2. **Sign up for Railway.app**:
   - Go to https://railway.app
   - Sign up with your GitHub account

3. **Create a new project**:
   - Click "New Project" → "Deploy from GitHub repo"
   - Select `rqz123/class-qa-starter`

4. **Configure**:
   - Railway will auto-detect it's a Python app
   - Add environment variable: `OPENAI_API_KEY`
   - Set start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`

5. **Deploy**:
   - Railway will automatically deploy
   - Generate a public domain in Settings → Networking

### Option 3: Deploy to Fly.io (Alternative)

1. **Install Fly CLI**:
   ```bash
   curl -L https://fly.io/install.sh | sh
   ```

2. **Login to Fly**:
   ```bash
   fly auth login
   ```

3. **Launch the app**:
   ```bash
   fly launch
   ```

4. **Set secrets**:
   ```bash
   fly secrets set OPENAI_API_KEY=your-key-here
   ```

5. **Deploy**:
   ```bash
   fly deploy
   ```

## Configuration Files

The repository includes these deployment files:

- **`render.yaml`**: Render.com configuration (auto-detected)
- **`Procfile`**: Process file for various platforms
- **`requirements.txt`**: Python dependencies

## Environment Variables

Required:
- `OPENAI_API_KEY`: Your OpenAI API key for AI features

Optional:
- `PORT`: Server port (auto-set by hosting platform)

## Important Notes

### Database Persistence

⚠️ **SQLite database will reset on each deployment** on free tiers. For production:
- Consider upgrading to a plan with persistent storage
- Or migrate to PostgreSQL (Render/Railway offer free PostgreSQL databases)

To migrate to PostgreSQL:
1. Create a PostgreSQL database on your platform
2. Update `database.py` connection string
3. Install `psycopg2-binary` in requirements.txt

### Audio File Storage

Audio files are stored locally in `audio_storage/`. On free tiers:
- Files will persist during runtime but may be cleared on restarts
- For production, consider using cloud storage (AWS S3, Cloudflare R2, etc.)

### Free Tier Limitations

Render.com Free Tier:
- Spins down after 15 minutes of inactivity
- First request after inactivity takes 30-60 seconds (cold start)
- 750 hours/month of uptime

Railway.app Free Tier:
- $5 credit per month
- No automatic sleep, stays active until credit runs out

## Testing Your Deployment

1. **Visit your deployed URL**:
   - Teacher page: `https://your-app.onrender.com/static/teacher.html`
   - Student page: `https://your-app.onrender.com/static/student.html`

2. **Test the flow**:
   - Create a class as teacher
   - Join class as student (use join code)
   - Send questions and answers
   - Test voice features

## Troubleshooting

### Build Fails
- Check Python version in `render.yaml` matches your local version
- Verify all dependencies are in `requirements.txt`
- Check Render build logs for specific errors

### App Crashes
- Check application logs in Render dashboard
- Verify environment variables are set correctly
- Check database initialization

### WebSocket Issues
- Ensure your hosting platform supports WebSockets
- Render.com and Railway both support WebSockets by default

### Cold Starts (Render Free Tier)
- First request after 15 min takes time to spin up
- Consider upgrading to paid plan ($7/month) to keep service active

## Monitoring

Once deployed, monitor your app:
- **Render Dashboard**: View logs, metrics, and deployment status
- **Application Logs**: Check for errors and issues
- **Uptime**: Use a service like UptimeRobot to ping your app and keep it alive

## Updating Your App

To deploy updates:

```bash
git add .
git commit -m "Your update message"
git push origin main
```

Render will automatically detect the push and redeploy your app.

## Custom Domain (Optional)

To use your own domain:
1. Go to Render dashboard → Settings
2. Add custom domain
3. Update DNS records as instructed
4. SSL certificate is automatically provisioned

## Support

- Render Docs: https://render.com/docs
- Railway Docs: https://docs.railway.app
- Fly Docs: https://fly.io/docs

---

**Recommended for beginners**: Start with Render.com free tier - it's the easiest to set up with GitHub integration!
