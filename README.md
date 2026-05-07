# genai_socialmedia_hw7
Yale SOM | MGT 575 GenAi &amp; Social Media | Homework 7 - Student ic439

Estrutura esperada do repositório:

```text
your-repo/
├── README.md
├── style.json
├── Lecture_17_AI_screenplays.pdf
├── requirements.txt
├── run_lecture_pipeline.py
├── lecture_agents/
└── projects/
    └── project_YYYYMMDD_HHMMSS/
        ├── premise.json
        ├── arc.json
        ├── slide_description.json
        └── slide_description_narration.json
```

## Como rodar

```bash
pip install -r requirements.txt
python run_lecture_pipeline.py --step all --new-project
```

## Arquivos de saída

- `style.json`: estilo e perfil de narração gerado a partir do transcript.
- `projects/project_YYYYMMDD_HHMMSS/premise.json`: ideia central da aula.
- `projects/project_YYYYMMDD_HHMMSS/arc.json`: estrutura narrativa.
- `projects/project_YYYYMMDD_HHMMSS/slide_description.json`: descrição por slide.
- `projects/project_YYYYMMDD_HHMMSS/slide_description_narration.json`: narração final por slide.
