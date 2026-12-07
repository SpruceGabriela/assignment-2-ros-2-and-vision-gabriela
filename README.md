# 🤖 CST8504 ROS 2 Assignments

ROS 2 Humble packages for CST8504:

- 👋 **Assignment 2 (Vision):** control turtlesim or a Create3 robot with hand gestures seen by the camera.
- 👂 **Assignment 3 (Hearing):** the laptop listens to speech, transcribes it with Whisper and speaks back what it heard.

## 🛠️ Setup on a new machine

Requires an SSH key added to GitHub (or copy `~/.ssh` from a machine that already has it).

```bash
mkdir -p ~/ros2_ws/src && cd ~/ros2_ws/src
git clone git@github.com:SpruceGabriela/assignment-2-ros-2-and-vision-gabriela.git
sudo apt install python3-pip
cd ~/ros2_ws
rosdep install -i --from-path src --rosdistro humble -y   # expect: #All required rosdeps installed successfully
```

Then install the extra Python packages for each assignment (sections below) and build:

```bash
cd ~/ros2_ws
colcon build
source install/local_setup.bash
```

⚠️ Install Python packages with the system Python (`/usr/bin/python3`), not a conda environment, because ROS 2 runs the nodes with the system Python.

---

## 👋 Assignment 2: Vision

| Package | Nodes | Description |
|---|---|---|
| 📨 `aisd_msgs` | — | Interfaces: the `Hand` message (`xpinky`, `xindex`) and the `Speak` service |
| 📷 `aisd_vision` | `image_publisher`, `hands` | Camera frames on `video_frames`; MediaPipe hand detection publishes `Hand` on `cmd_hand` |
| 🚗 `aisd_motion` | `move` | Converts `Hand` messages into `Twist` commands on `cmd_vel` |

```
camera → image_publisher ──video_frames──▶ hands ──cmd_hand──▶ move ──cmd_vel──▶ turtlesim / Create3
```

### 📦 Extra setup

`rosdep` installs the latest `mediapipe`, which pulls in numpy 2.x and OpenCV 5. Those are incompatible with ROS 2 Humble's `cv_bridge` and with the MediaPipe `solutions` API used by `hands.py`. Pin compatible versions:

```bash
sudo pip install "numpy==1.25.2" "opencv-contrib-python==4.10.0.84" "mediapipe==0.10.14"
```

### ▶️ Running

The camera is only available when the user is logged in to the console.

```bash
source ~/ros2_ws/install/local_setup.bash

# 🐢 turtlesim (VM): higher speeds so the turtle moves visibly
ros2 run turtlesim turtlesim_node --ros-args --remap /turtle1/cmd_vel:=cmd_vel &
ros2 run aisd_vision image_publisher &
ros2 run aisd_motion move --ros-args -p linear_speed:=2.0 -p angular_speed:=2.0 &
ros2 run aisd_vision hands

# 🤖 Create3 (loaner laptop): no turtlesim, default speeds
ros2 run aisd_vision image_publisher &
ros2 run aisd_motion move &
ros2 run aisd_vision hands
```

✋ Gestures (right hand):

- 👉 Index finger on the right side of the **camera image** (your left, since the camera is not mirrored): turn right. Left side of the image: turn left. Middle: no rotation.
- 🔙 Back of the hand facing the camera: move forward. Palm facing the camera: stay still.

⚙️ Speed parameters of `move`:

| Parameter | Default | What it controls |
|---|---|---|
| 🏃 `linear_speed` | `0.2` | Forward speed when the hand says **come** |
| 🔄 `angular_speed` | `0.1` | Turning speed when the index finger is on the left or right |

💡 The defaults are safe speeds for the Create3. The node logs the speeds it is using when it starts.

---

## 👂 Assignment 3: Hearing

| Package | Nodes | Description |
|---|---|---|
| 🎙️ `aisd_hearing` | `recording_publisher`, `words_publisher`, `speak_client` | Records speech, transcribes it with Whisper and sends the text to be spoken |
| 🔊 `aisd_speaking` | `speak` | Offers the `speak` service: converts text to speech with gTTS and plays it |

```
microphone → recording_publisher ──recording──▶ words_publisher ──words──▶ speak_client ──speak (service)──▶ speak → speakers
```

- 📁 `recording` carries the path of each recorded `.wav` file; 📝 `words` carries the transcribed text.
- 💬 `speak_client` asks `speak` to say `I heard: "<text>"`.

### 📦 Extra setup (loaner laptop)

```bash
sudo apt install python-is-python3 alsa-utils ffmpeg
pip install git+https://github.com/openai/whisper.git
pip install pydub gtts
python3 -c "import numpy; print(numpy.__version__)"   # must still be 1.25.2 for Assignment 2
```

After `colcon build`, create the folder where the recordings are saved:

```bash
mkdir -p ~/ros2_ws/install/aisd_hearing/share/aisd_hearing/recordings
```

### ▶️ Running

The microphone and speakers are only available when the user is logged in to the console.

```bash
source ~/ros2_ws/install/local_setup.bash
ros2 run aisd_speaking speak & ros2 run aisd_hearing recording_publisher & ros2 run aisd_hearing words_publisher & ros2 run aisd_hearing speak_client &
```

🗣️ Speak a short phrase in English and pause; the laptop answers `I heard: ...`. The first run downloads the Whisper "base" model.

### 🧠 Bonus: answers with Ollama

`ollama_client` (in `aisd_hearing`) subscribes to `words`, sends the text to a local [Ollama](https://ollama.com) model and calls the `speak` service with the model's answer. Words that arrive while it is still answering are ignored.

```
words_publisher ──words──▶ ollama_client ──speak (service)──▶ speak → speakers
                               └── HTTP ──▶ Ollama (localhost:11434)
```

Setup (once):

```bash
curl -fsSL https://ollama.com/install.sh | sh   # also starts the ollama service
ollama pull qwen2.5:0.5b
ollama run qwen2.5:0.5b "In one sentence, what is a robot?"   # test
```

Run it instead of `speak_client` (otherwise the laptop repeats your words and also answers):

```bash
ros2 run aisd_speaking speak & ros2 run aisd_hearing recording_publisher & ros2 run aisd_hearing words_publisher & ros2 run aisd_hearing ollama_client &
```

⚙️ Parameters: `model` (default `qwen2.5:0.5b`) and `url` (default `http://localhost:11434/api/generate`), e.g. `ros2 run aisd_hearing ollama_client --ros-args -p model:=gemma3:1b`.

---

## 🛑 Stopping the nodes

`kill %N` only stops the `ros2 run` launcher and can leave the node running. Stop them by name instead:

```bash
pkill -f aisd_vision; pkill -f aisd_motion; pkill -f turtlesim       # Assignment 2
pkill -f aisd_hearing; pkill -f aisd_speaking                         # Assignment 3
```
