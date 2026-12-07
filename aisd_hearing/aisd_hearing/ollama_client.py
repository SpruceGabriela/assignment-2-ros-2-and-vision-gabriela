#!/usr/bin/env python
import threading  # runs the Ollama request in the background so the node keeps working

import requests  # sends HTTP requests to the Ollama server

from std_msgs.msg import String  # the 'words' topic carries a String: the text Whisper heard
from aisd_msgs.srv import Speak  # the 'speak' service: request.words is the text to say out loud
import rclpy  # ROS 2 client library for Python
from rclpy.node import Node


class OllamaClient(Node):
    """
    A ROS 2 node that answers what it hears instead of repeating it.
    It subscribes to the 'words' topic, sends the words to a local Ollama language model,
    and calls the 'speak' service with the model's reply.
    """
    def __init__(self):
        super().__init__('ollama_client')  # node name shown by 'ros2 node list'

        # ROS parameters, so they can be changed from the command line without editing the code:
        # ros2 run aisd_hearing ollama_client --ros-args -p model:=gemma3:1b
        self.declare_parameter('model', 'qwen2.5:0.5b')  # small model (~400 MB) so it fits next to Whisper
        self.declare_parameter('url', 'http://localhost:11434/api/generate')  # Ollama's local HTTP API
        self.model = self.get_parameter('model').value
        self.url = self.get_parameter('url').value

        # client of the 'speak' service offered by the speak node (aisd_speaking)
        self.cli = self.create_client(Speak, 'speak')
        while not self.cli.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('service not available, waiting again...')

        # subscribe to the text transcribed by words_publisher, queue size 10
        self.subscription = self.create_subscription(String, 'words', self.listener_callback, 10)

        # True while the model is thinking or the answer is being spoken
        self.busy = False

        self.get_logger().info('Using Ollama model "%s"' % self.model)

    def listener_callback(self, msg):
        """
        Called every time words_publisher publishes new text on the 'words' topic.
        """
        question = msg.data.strip()
        if not question:
            return  # Whisper returned nothing (only noise was recorded)

        # The model takes a few seconds to answer. If new words arrive while we are still
        # answering, ignore them instead of queueing them, so the robot does not keep
        # talking about old questions.
        if self.busy:
            self.get_logger().info('Still answering, ignored: "%s"' % question)
            return
        self.busy = True

        self.get_logger().info('I heard: "%s"' % question)
        # ask Ollama in a background thread, so this callback returns right away
        # and the node can keep receiving (and ignoring) messages meanwhile
        threading.Thread(target=self.ask_ollama, args=(question,), daemon=True).start()

    def ask_ollama(self, question):
        """
        Sends the question to Ollama and asks the speak service to say the answer.
        """
        try:
            # 'system' tells the model how to behave; short answers are faster to generate and to speak
            # 'stream': False returns the whole answer in one JSON response instead of word by word
            reply = requests.post(self.url, json={
                'model': self.model,
                'system': 'You are a friendly robot. Answer in one or two short sentences.',
                'prompt': question,
                'stream': False,
            }, timeout=60)
            reply.raise_for_status()  # raise an error if Ollama answered with an HTTP error
            answer = reply.json()['response'].strip()  # the generated text is in the 'response' field
        except Exception as e:
            # usually the Ollama server is not running or the model was not pulled
            self.get_logger().error('Ollama request failed: %s' % e)
            answer = 'Sorry, I could not think of an answer.'

        self.get_logger().info('Ollama answered: "%s"' % answer)

        # call the speak service asynchronously; done_speaking runs when the speech has finished
        request = Speak.Request()
        request.words = answer
        future = self.cli.call_async(request)
        future.add_done_callback(self.done_speaking)

    def done_speaking(self, future):
        """
        Called when the speak service has finished saying the answer.
        """
        self.get_logger().info('Speak service replied: "%s"' % future.result().response)
        self.busy = False  # ready for the next question


def main(args=None):
    """
    main is the entry point called by 'ros2 run aisd_hearing ollama_client' (defined in setup.py).
    """
    rclpy.init(args=args)  # start ROS 2
    ollama_client = OllamaClient()  # create the node
    rclpy.spin(ollama_client)  # process callbacks until Ctrl+C
    ollama_client.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
