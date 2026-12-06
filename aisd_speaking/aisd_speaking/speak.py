import io  # in-memory files (BytesIO), so the audio never has to be written to disk
from gtts import gTTS  # Google Text-to-Speech: turns text into spoken audio (mp3)
from pydub import AudioSegment  # loads and decodes audio (uses ffmpeg to read the mp3)
from pydub.playback import play  # plays an AudioSegment on the speakers
from aisd_msgs.srv import Speak  # our service type: request has 'words', response has 'response'

import rclpy  # ROS 2 client library for Python
from rclpy.node import Node


class SpeakService(Node):
    """
        A service node that receives text and speaks it out loud.
        It offers the 'speak' service (type aisd_msgs/srv/Speak), which is called by the speak_client node.
        The class is not named Speak because Speak is already the name of the service type.
    """

    def __init__(self):
        super().__init__('speak')  # 'speak' is the node name shown by 'ros2 node list'
        # create the service: type Speak, service name 'speak' (the name speak_client looks for),
        # and speak_callback is called every time a client sends a request
        self.srv = self.create_service(Speak, 'speak', self.speak_callback)

    def speak_callback(self, request, response):
        """
            Called for each request: converts request.words to speech, plays it,
            and answers the client with "OK" once the audio has finished playing.
        """
        # create an empty file in memory to hold the audio file
        with io.BytesIO() as f:
            # convert the requested text to English speech and write the mp3 into the in-memory file
            gTTS(text=request.words, lang='en').write_to_fp(f)
            # go back to the start of the file so it can be read from the beginning
            f.seek(0)
            # decode the audio file into an AudioSegment (raw audio that can be played)
            song = AudioSegment.from_file(f, format="mp3")
            # play the audio on the speakers (blocks until it finishes)
            play(song)
            # fill in the service response to tell the client the words were spoken
            response.response = "OK"
            # send the response back to the client
            return response


def main(args=None):
    """
        main is the entry point called by 'ros2 run aisd_speaking speak' (defined in setup.py).
        It creates the SpeakService node and keeps it running, waiting for requests.
    """
    rclpy.init(args=args)  # start ROS 2

    speak_service = SpeakService()  # create the service node

    rclpy.spin(speak_service)  # keep the node alive, handling requests until the process is stopped

    speak_service.destroy_node()  # clean up the node
    rclpy.shutdown()  # stop ROS 2


if __name__ == '__main__':
    main()  # run main if the file is executed directly
