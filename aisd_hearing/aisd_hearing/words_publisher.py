#!/usr/bin/env python

from std_msgs.msg import String  # String message type, used for both topics (file path in, words out)
from aisd_msgs.srv import Speak  # Speak service type (not used in this node, it is used by speak_client)
import rclpy  # ROS 2 client library for Python
from rclpy.node import Node

import wave  # reads .wav audio files
import struct  # converts raw bytes into numbers

import sys
import glob
import os

import whisper  # OpenAI Whisper: speech-to-text machine learning model

class WordsPublisher(Node):
    """
    A ROS 2 node that subscribes to the 'recording' topic,
    processes the audio data using the Whisper model,
    and publishes the transcribed text to the 'words' topic.
    """
    def __init__(self):
        super().__init__('words_publisher')  # 'words_publisher' is the node name shown by 'ros2 node list'
        # publisher for the transcribed text on the 'words' topic (the speak_client node subscribes to it), queue size 10
        self.publisher_ = self.create_publisher(String, 'words', 10)
        # subscribe to the 'recording' topic, where recording_publisher publishes the PATH of each new .wav file
        self.subscription = self.create_subscription(
            String,  # message type: the path of the audio file as text
            'recording',  # topic published by recording_publisher
            self.listener_callback,  # called every time a new recording path arrives
            10)  # queue size 10
        self.subscription  # prevent unused variable warning

        # load the Whisper "base" model only once, because loading it is slow; it is reused for every recording
        self.model = whisper.load_model("base")

    def listener_callback(self, msg):
        """
        Callback function that processes incoming audio data,
        transcribes it using the Whisper model, and publishes the result.
        """
        self.get_logger().info('whisper is analysing: "%s"' % msg.data)  # log which audio file is being processed
        audio_file = wave.open(msg.data)  # open the .wav file whose path came in the message
        fs = audio_file.getframerate()  # sampling rate of the recording (16000 samples per second)
        audio_string = audio_file.readframes(-1)  # read all the audio frames as raw bytes (-1 = the whole file)
        # convert every 2 bytes into a signed 16-bit number ("<h" = little endian short), one number per sample
        # this list is not used afterwards, from what I understand, Whisper reads the audio directly from the file path, leaving because its a part of the template
        audio = [struct.unpack("<h", audio_string[i:i+2])[0]
                 for i in range(0, len(audio_string), 2)]

        text = String()  # create a new String message for the result
        text.data = self.mystt(fs, msg.data)  # transcribe the audio file into text (speech-to-text)
        self.get_logger().info('I heard: "%s"' % text.data)  # log what was understood
        self.publisher_.publish(text)  # publish the text on the 'words' topic

    def mystt(self,fs, audio):
        """
        "my speech-to-text": transcribes the audio file (audio is the file path) with Whisper and returns the text.
        """
        # run Whisper on the file: fp16=False because there is no GPU (fp16 only works on GPU), language fixed to English
        transcription = self.model.transcribe(audio,fp16=False, language='English')
        self.get_logger().info('transcribe_result is: "%s"' % transcription['text'])  # log the raw Whisper result
        return transcription['text'].strip()  # return the text without spaces at the start and end

def main(args=None):
    """
    main is the entry point called by 'ros2 run aisd_hearing words_publisher' (defined in setup.py).
    """
    rclpy.init(args=args)  # start ROS 2
    words_publisher = WordsPublisher()  # create the node (this also loads the Whisper model)
    rclpy.spin(words_publisher)  # keep the node running, calling listener_callback for each new recording
    words_publisher.destroy_node()  # clean up the node when it stops
    rclpy.shutdown()  # stop ROS 2

if __name__ == "__main__":
    main()  # run main if the file is executed directly
