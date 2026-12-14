import json
from transformers import AutoTokenizer, AutoModelForCausalLM
# from openai import OpenAI
import os
import torch
from dotenv import load_dotenv

load_dotenv()

class LLM:
    def __init__(
        self,
        temperature: int = 0,
        model_name: str = "Qwen/Qwen2.5-1.5B-Instruct",
        response_format: dict = {"type": "json_object"},
        system_prompt: str = ""
    ):
        self.model_name = model_name
        self.temperature = temperature
        self.response_format = response_format
        self.system_prompt = system_prompt

        print(f"Loading local model '{self.model_name}' (this may take a moment)...")
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForCausalLM.from_pretrained(model_name, torch_dtype="auto", device_map="auto")

    def generate(self, prompt: str):
        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": prompt},
        ]

        print("Input generation started..")
        model_inputs = self.tokenizer.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        ).to(self.model.device)

        print("Input generation completed..")

        print("Output generation started..")
        with torch.no_grad():
            generated_ids = self.model.generate(
                **model_inputs,
                max_new_tokens=1024,
                temperature=self.temperature if self.temperature > 0 else None,
                do_sample=True if self.temperature > 0 else False,
            )

        print("Output generation completed..")
        print("Stripping out the prompt tokens from the output started..")
        # Strip out the prompt tokens from the output
        generated_ids = [
            output_ids[len(input_ids) :]
            for input_ids, output_ids in zip(
                model_inputs.input_ids, generated_ids
            )
        ]

        print("Batch decoding started..")
        response_content = self.tokenizer.batch_decode(
            generated_ids, skip_special_tokens=True
        )[0]
        return response_content
