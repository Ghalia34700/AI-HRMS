from typing import List

from crewai import Agent, Crew, Process, Task
from crewai.agents.agent_builder.base_agent import BaseAgent
from crewai.project import CrewBase, agent, crew, task

from core.tools import basic_llm


@CrewBase
class AnswerEvaluationCrew:
    """Scores a candidate's interview answers against the job."""

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    @agent
    def answer_evaluator(self) -> Agent:
        return Agent(
            config=self.agents_config["answer_evaluator"],
            llm=basic_llm,
            verbose=True,
        )

    @task
    def answer_evaluation_task(self) -> Task:
        return Task(config=self.tasks_config["answer_evaluation_task"])

    @crew
    def crew(self) -> Crew:
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
