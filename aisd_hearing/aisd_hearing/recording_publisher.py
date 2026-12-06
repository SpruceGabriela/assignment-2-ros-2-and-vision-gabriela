#!/usr/bin/env python
from ament_index_python.packages import get_package_share_directory  # finds the install/share folder of a package
from sys import byteorder  # 'little' or 'big': the byte order of this computer
import sys  # command line arguments (sys.argv) and sys.exit
from array import array  # compact arrays of numbers (used for the audio samples)
from struct import pack  # converts numbers back into raw bytes
import os

import pyaudio  # access to the microphone (PortAudio)
import wave  # writes .wav audio files
import audioop  # audio operations (resampling)

import rclpy  # ROS 2 client library for Python
from rclpy.node import Node
from std_msgs.msg import String  # the message published is a String: the path of the .wav file


THRESHOLD = 500  # sample values below this are considered silence
CHUNK_SIZE = 1024  # number of samples read from the microphone at a time
FORMAT = pyaudio.paInt16  # each sample is a signed 16-bit integer

class RecordingPublisher(Node):
    """
    A ROS 2 node that records speech from the microphone, one phrase at a time,
    saves each phrase as a .wav file and publishes the file path on the 'recording' topic.
    """
    def __init__(self):
        super().__init__('recording_publisher')  # node name shown by 'ros2 node list'
        # publisher of the .wav file paths on the 'recording' topic (words_publisher subscribes to it), queue size 10
        self.publisher_ = self.create_publisher(String, 'recording', 10)
        self.listening = False  # flag so the recording loop is only started once
        # after the node starts, the timer calls listen; the flag makes every later call return right away
        self.create_timer(1,self.listen) # check once per second

    def listen(self):
        """
        Starts the endless recording loop: record a phrase, save it to a file, publish the file path, repeat.
        """
        # if the loop is already running, do nothing (the timer keeps calling listen every second)
        if self.listening:
            return
        else:
            self.listening = True  # mark that the recording loop has started
        ##################################
        # TODO (not required for Assignment 3) Change the audio_path to a parameter
        ##################################
        # recordings are saved in install/aisd_hearing/share/aisd_hearing/recordings (created with mkdir after building)
        audio_path = get_package_share_directory('aisd_hearing')
        audio_path =  audio_path + "/recordings"
        device = find_device(sys.argv)  # choose the microphone: the 'default' device, or the index given on the command line
        rate = 16000  # record 16000 samples per second (the rate speech recognition models expect)
        while 1:  # record forever, one phrase per iteration
            # use the current ROS time in nanoseconds as a unique file name
            current_time = str(self.get_clock().now().nanoseconds)
            audio_file = "{}/{}.wav".format(audio_path, current_time)

            try:
                # record from the microphone until the speaker stops talking, and save the .wav file
                record_to_file(audio_file, rate=rate, device=device)
            except:
                # usually a wrong device index or a missing recordings folder
                print("Error recording audio. Check your audio device index.")
                sys.exit(1)

            # publish the path of the new .wav file so words_publisher can transcribe it
            msg = String()
            msg.data = audio_file
            self.publisher_.publish(msg)

# The following 6 functions were copied from unr_deepspeech_client.py (see unr_deepspeech LICENSE)
def is_silent(snd_data):
    "Returns 'True' if below the 'silent' threshold"
    # the chunk is silent if even its loudest sample is below THRESHOLD
    return max(snd_data) < THRESHOLD

def normalize(snd_data):
    "Average the volume out"
    MAXIMUM = 16384  # target peak value (half of the 16-bit maximum, to avoid distortion)
    # factor that makes the loudest sample reach MAXIMUM
    times = float(MAXIMUM)/max(abs(i) for i in snd_data)

    # multiply every sample by that factor, so quiet and loud recordings end up at a similar volume
    r = array('h')
    for i in snd_data:
        r.append(int(i*times))
    return r

def trim(snd_data):
    "Trim the blank spots at the start and end"
    def _trim(snd_data):
        # drop samples until the first one louder than THRESHOLD, then keep everything after it
        snd_started = False
        r = array('h')

        for i in snd_data:
            if not snd_started and abs(i)>THRESHOLD:
                snd_started = True
                r.append(i)

            elif snd_started:
                r.append(i)
        return r

    # Trim to the left
    snd_data = _trim(snd_data)

    # Trim to the right (reverse, trim the start, reverse back)
    snd_data.reverse()
    snd_data = _trim(snd_data)
    snd_data.reverse()
    return snd_data

def add_silence(snd_data, seconds, rate):
    "Add silence to the start and end of 'snd_data' of length 'seconds' (float)"
    # seconds*rate zero samples = that many seconds of silence before the speech
    r = array('h', [0 for i in range(int(seconds*rate))])
    r.extend(snd_data)  # the speech
    r.extend([0 for i in range(int(seconds*rate))])  # and the same silence after it
    return r

def record(rate, device):
    """
    Record a word or words from the microphone and
    return the data as an array of signed shorts.

    Normalizes the audio, trims silence from the
    start and end, and pads with 0.5 seconds of
    blank sound to make sure VLC et al can play
    it without getting chopped off.
    """
    # open the microphone: 16-bit samples, 1 channel (mono), at the given rate and device
    p = pyaudio.PyAudio()
    stream = p.open(format=FORMAT, channels=1, rate=rate,
        input=True, output=True, frames_per_buffer=CHUNK_SIZE,
        input_device_index=device)

    num_silent = 0  # how many silent chunks in a row since the speech started
    snd_started = False  # becomes True when the first non-silent chunk arrives

    r = array('h')  # all recorded samples

    while 1:
        # read the next CHUNK_SIZE samples from the microphone
        # little endian, signed short
        snd_data = array('h', stream.read(CHUNK_SIZE, exception_on_overflow=False))
        if byteorder == 'big':
            snd_data.byteswap()  # fix the byte order on big-endian computers
        r.extend(snd_data)

        silent = is_silent(snd_data)

        if silent and snd_started:
            num_silent += 1  # speech has started and this chunk is quiet: count it
        elif not silent and not snd_started:
            snd_started = True  # first sound detected: the speaker started talking

        # stop after more than 30 silent chunks (~2 seconds at 16000 Hz) once speech has started
        if snd_started and num_silent > 30:
            break

    # bytes per sample (2 for 16-bit), needed to write the .wav file; then release the microphone
    sample_width = p.get_sample_size(FORMAT)
    stream.stop_stream()
    stream.close()
    p.terminate()

    r = normalize(r)  # even out the volume
    r = trim(r)  # remove the silence at the start and end
    r = add_silence(r, 0.5, rate)  # add 0.5 s of silence on both sides
    return sample_width, r

def record_to_file(path, rate, device):
    "Records from the microphone and outputs the resulting data to 'path'"
    sample_width, data = record(rate, device)  # record one phrase

    # the file is always saved at 16000 Hz: resample if the recording used another rate,
    # otherwise just convert the samples into little-endian bytes
    if rate != 16000:
        data_16GHz = audioop.ratecv(data, sample_width, 1, rate, 16000, None)[0]
    else:
        data_16GHz = pack('<' + ('h'*len(data)), *data)

    # write a mono, 16-bit, 16000 Hz .wav file
    wf = wave.open(path, 'wb')
    wf.setnchannels(1)
    wf.setsampwidth(sample_width)
    wf.setframerate(16000)
    wf.writeframes(data_16GHz)
    wf.close()

def find_device(args):
    """
    Chooses the microphone: the index given on the command line, or the device named 'default'.
    Running with -1 as the argument only lists the input devices and exits.
    """
    p = pyaudio.PyAudio()
    info = p.get_host_api_info_by_index(0)
    numdevices = info.get('deviceCount')  # how many audio devices exist

    device = -1  # -1 means "not found yet"

    # a device index was given on the command line (e.g. ros2 run aisd_hearing recording_publisher 2)
    if len(args) > 1 and args[1] != "--ros-args":
        if args[1] == "-1":
            print("\nListing audio devices and exiting: ")
            # Print audio devices
            # Ref: https://stackoverflow.com/a/39677871
            for i in range(0, numdevices):
                if (p.get_device_info_by_host_api_device_index(0, i).get('maxInputChannels')) > 0:
                    print("Input Device id ", i, " - ", p.get_device_info_by_host_api_device_index(0, i).get('name'))
            sys.exit(0)
        else:
            try:
                device = int(args[1])  # use the given device index
            except ValueError:
                print("Invalid audio device id.")
                print("usage: ros2 run aisd_hearing recording_publisher [audio_device_index]")
                sys.exit(1)
    elif len(args) == 1 or (len(args) > 1 and args[1] == "--ros-args"): # search for default device
        # look for an input device (one with input channels) named 'default'
        for i in range(0, numdevices):
             if (p.get_device_info_by_host_api_device_index(0, i).get('maxInputChannels')) > 0:
                 if p.get_device_info_by_host_api_device_index(0, i).get('name') == 'default':
                     device = i
                     print("Using device {}".format(i))
                     break
        if device == -1:
            # no 'default' device: list the input devices so the user can pass one by index
            print("Unable to find default device. Here are the available audio devices: ")
            for i in range(0, numdevices):
                if (p.get_device_info_by_host_api_device_index(0, i).get('maxInputChannels')) > 0:
                    print("Input Device id ", i, " - ", p.get_device_info_by_host_api_device_index(0, i).get('name'))
            sys.exit(1)
    else:
        print("usage: ros2 run aisd_hearing recording_publisher [audio_device_index]")
        sys.exit(1)

    return device

def main(args=None):
    """
    main is the entry point called by 'ros2 run aisd_hearing recording_publisher' (defined in setup.py).
    """
    rclpy.init(args=args)  # start ROS 2
    recording_publisher = RecordingPublisher()  # create the node
    rclpy.spin(recording_publisher)  # run the node (the timer starts the recording loop)
    recording_publisher.destroy_node()  # clean up the node when it stops
    rclpy.shutdown()  # stop ROS 2

if __name__ == "__main__":
    main()  # run main if the file is executed directly
