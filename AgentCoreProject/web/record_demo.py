"""Record the TripPilot demo video against a running web app (serve_local.py).

  python AgentCoreProject/web/record_demo.py [http://127.0.0.1:8765]   -> docs/trippilot-demo.webm / .mp4
Drives the real UI: plan -> compare -> hold -> app approval -> confirm -> simulated cancellation ->
replacement options -> app approval -> rebooking. Waits for the agent at each step.
"""
import pathlib
import shutil
import subprocess
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
OUT = pathlib.Path(__file__).resolve().parents[2] / "docs"
AGENT_WAIT = 240_000


def wait_agent(pg):
    pg.wait_for_timeout(800)
    pg.wait_for_selector("#agent-state:not(.busy)", timeout=AGENT_WAIT)
    pg.wait_for_timeout(2500)


def caption(pg, text):
    pg.evaluate("""t => { let c = document.getElementById('demo-cap');
      if (!c) { c = document.createElement('div'); c.id = 'demo-cap';
        c.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:999;background:#142C46;color:#fff;padding:10px 20px;border-radius:999px;font:600 15px Inter,Segoe UI,sans-serif;box-shadow:0 8px 24px rgba(20,44,70,.35)';
        document.body.appendChild(c); }
      c.textContent = t; }""", text)


def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, record_video_dir=str(OUT / "_video"),
                            record_video_size={"width": 1440, "height": 900})
        pg = ctx.new_page()
        pg.goto(URL)
        pg.wait_for_selector("#messages .msg.agent")
        caption(pg, "TripPilot · traveler TRV-01 (synthetic) · DXB → LHR business trip")
        pg.wait_for_timeout(3000)

        caption(pg, "1 · Natural-language request → optimize_itinerary scores every flight × hotel")
        pg.click(".chip >> nth=0")
        wait_agent(pg)
        caption(pg, "2 · Cheapest · balanced · flexible: total, refundable amount, cancellation exposure")
        pg.mouse.wheel(0, 500); pg.wait_for_timeout(3000); pg.mouse.wheel(0, -500); pg.wait_for_timeout(1500)

        caption(pg, "3 · Hold the balanced option (24 h hold, nothing charged)")
        pg.click("[data-hold='balanced']")
        wait_agent(pg)

        caption(pg, "4 · Approval comes from the app, bound to this booking and amount")
        pg.click("#btn-confirm"); pg.wait_for_timeout(2500)
        pg.click("#m-ok")
        wait_agent(pg)
        caption(pg, "Booking confirmed with a verified, single-use approval")
        pg.wait_for_timeout(2500)

        caption(pg, "5 · Simulated airline cancellation (clearly labelled synthetic)")
        pg.click(".tab[data-view='recovery']"); pg.wait_for_timeout(1500)
        pg.click("#simulate")
        wait_agent(pg)
        caption(pg, "6 · Replacement flights that keep the hotel · net additional expense")
        pg.wait_for_timeout(3500)

        caption(pg, "7 · Approve the recommended rebooking in the app")
        pg.click("[data-rebook='0']"); pg.wait_for_timeout(2500)
        pg.click("#m-ok")
        wait_agent(pg)
        caption(pg, "8 · Recovered booking: new flight, hotel kept, full audit history")
        pg.evaluate("document.getElementById('recovered-card')?.scrollIntoView({behavior:'smooth'})")
        pg.wait_for_timeout(4000)

        caption(pg, "Agent activity = real tool executions · prompt cache reused across turns")
        pg.click(".tab[data-view='workspace']"); pg.wait_for_timeout(4000)
        video = pg.video.path()
        ctx.close(); b.close()

    webm = OUT / "trippilot-demo.webm"
    shutil.move(video, webm); shutil.rmtree(OUT / "_video", ignore_errors=True)
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(webm), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "23", str(OUT / "trippilot-demo.mp4")], check=True)
    print("video:", webm)


if __name__ == "__main__":
    main()
