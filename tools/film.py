from pathlib import Path
import subprocess
import tempfile

import imageio_ffmpeg

from desktop import ROOT, editor, isolated_environment


def main():
    output = ROOT / "dist" / "vbr.mp4"
    output.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vbr-film-") as work:
        env = isolated_environment(work)
        movie = Path(work) / "film.avi"
        subprocess.run([
            editor(), "--path", "game",
            "--rendering-method", "gl_compatibility", "--resolution", "1280x720",
            "--fixed-fps", "30", "--write-movie", movie, "--script", "../tests/film.gd",
        ], env=env, cwd=ROOT, check=True)
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([
            ffmpeg, "-y", "-loglevel", "error", "-i", movie, "-an",
            "-vf", "trim=start_frame=4,setpts=PTS-STARTPTS,scale=out_range=tv,format=yuv420p", "-c:v", "libx264",
            "-color_range", "tv", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", output,
        ], check=True)
        subprocess.run([ffmpeg, "-v", "error", "-xerror", "-i", output, "-f", "null", "-"], check=True)


if __name__ == "__main__":
    main()
