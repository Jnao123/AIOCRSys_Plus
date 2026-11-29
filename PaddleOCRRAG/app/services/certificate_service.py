"""
证书服务层
处理证书加分计算和分析的业务逻辑
"""
import json
import re
import logging
from datetime import datetime
from typing import Dict, Any, Optional
from app.core.llm_manager import LLMManager

logger = logging.getLogger(__name__)


COMPETITION_SCORE_MAP = {
    "A": {
        "国家级特等奖": 40,
        "国家级一等奖": 30,
        "国家级二等奖": 25,
        "国家级三等奖": 20,
        "省部级特等奖": 25,
        "省部级一等奖": 20,
        "省部级二等奖": 15,
        "省部级三等奖": 10,
        "市级特等奖": 15,
        "市级一等奖": 12,
        "市级二等奖": 10,
        "市级三等奖": 8,
        "校级一等奖": 8,
        "校级二等奖": 6,
        "校级三等奖": 4,
    },
    "B": {
        "国家级一等奖": 25,
        "国家级二等奖": 20,
        "国家级三等奖": 15,
        "省部级一等奖": 15,
        "省部级二等奖": 10,
        "省部级三等奖": 8,
    },
}


class CertificateService:
    """证书服务类"""
    
    def __init__(self):
        """初始化证书服务"""
        self._llm_manager = None
        self._vector_db = None
    
    @property
    def llm_manager(self):
        """延迟加载LLM管理器"""
        if self._llm_manager is None:
            self._llm_manager = LLMManager()
        return self._llm_manager
    
    @property
    def vector_db(self):
        """延迟加载向量数据库"""
        if self._vector_db is None:
            from app.rag.vector_db.vector_db import get_vector_db
            self._vector_db = get_vector_db()
        return self._vector_db
    
    def _retrieve_rules(self, query: str, top_k: int = 3) -> tuple:
        """检索相关规则
        
        Args:
            query: 查询文本
            top_k: 检索结果数量
            
        Returns:
            (格式化的规则文本, 规则列表)
        """
        try:
            results = self.vector_db.search_relevant(
                query=query,
                top_k=top_k,
                similarity_threshold=0.3
            )
            
            documents = results.get("documents", [])
            metadatas = results.get("metadatas", [])
            
            if not documents:
                logger.warning(f"未找到相关规则: {query[:50]}")
                return "", []
            
            rules_parts = []
            rules_list = []
            for i, (doc, meta) in enumerate(zip(documents, metadatas), 1):
                category = meta.get("category", "未知类别") if meta else "未知类别"
                rules_parts.append(f"[规则{i}] 类别: {category}\n{doc}")
                rules_list.append({
                    "id": i,
                    "category": category,
                    "content": doc,
                    "metadata": meta
                })
            
            rules = "\n\n".join(rules_parts)
            logger.info(f"检索到{len(documents)}条相关规则")
            return rules, rules_list
            
        except Exception as e:
            logger.error(f"检索规则失败: {str(e)}")
            return "", []

    @staticmethod
    def _compact_text(text: str) -> str:
        """移除 OCR 文本中的空白和标点，便于稳定匹配竞赛名称。"""
        return re.sub(r"[\W_]+", "", text or "", flags=re.UNICODE).lower()

    @staticmethod
    def _extract_competition_level(certificate_text: str) -> Optional[str]:
        """提取实际获奖赛段；省赛信号优先于赛事品牌中的“全国”。"""
        level_patterns = (
            ("省部级", r"省部级|省级(?:赛|竞赛|决赛)?|省赛|赛区"),
            ("国家级", r"国家级|国赛|全国总决赛|全国决赛"),
            ("市级", r"市级(?:赛|竞赛|决赛)?|市赛"),
            ("校级", r"校级(?:赛|竞赛|决赛)?|校赛|院级"),
        )
        for level, pattern in level_patterns:
            if re.search(pattern, certificate_text or "", re.IGNORECASE):
                return level
        return None

    @staticmethod
    def _extract_award_level(certificate_text: str) -> Optional[str]:
        """从证书全文提取奖项等级。"""
        award_patterns = (
            ("特等奖", r"特等奖"),
            ("一等奖", r"一等奖|金奖|第一名|冠军"),
            ("二等奖", r"二等奖|银奖|第二名|亚军"),
            ("三等奖", r"三等奖|铜奖|第三名|季军"),
            ("优秀奖", r"优秀奖|优胜奖"),
        )
        for award, pattern in award_patterns:
            if re.search(pattern, certificate_text or "", re.IGNORECASE):
                return award
        return None

    def _calculate_competition_score(
        self,
        certificate_text: str,
    ) -> Optional[Dict[str, Any]]:
        """按竞赛名单和综测分值表做确定性评分，无法完整识别时返回 None。"""
        level = self._extract_competition_level(certificate_text)
        award = self._extract_award_level(certificate_text)
        if not level or not award:
            return None

        try:
            from app.rag.preprocessors.competition_mapper import get_competition_mapper

            mapper = get_competition_mapper()
        except Exception as exc:
            logger.warning("加载学科竞赛名称列表失败，降级到 RAG/LLM: %s", exc)
            return None

        compact_certificate = self._compact_text(certificate_text)
        candidates = []
        for info in mapper.get_all_competitions():
            base_name = re.sub(
                r"[（(][^）)]*[）)]?",
                "",
                info.standard_name,
            ).strip()
            compact_base = self._compact_text(base_name)
            if len(compact_base) < 6 or compact_base not in compact_certificate:
                continue

            level_matches = info.level == level
            candidates.append((level_matches, len(compact_base), info))

        if not candidates:
            return None

        same_level_candidates = [item for item in candidates if item[0]]
        if same_level_candidates:
            _, _, competition = max(
                same_level_candidates,
                key=lambda item: (item[1], item[2].standard_name),
            )
            competition_name = competition.standard_name
            matched_list_level = competition.level
        elif level in {"市级", "校级"}:
            # 名单通常只列国赛/省赛。市赛、校赛仍以证书实际赛段计分，
            # 名单中的同名赛事仅用于确认竞赛类别。
            candidate_types = {item[2].competition_type for item in candidates}
            if len(candidate_types) != 1:
                logger.info("同名竞赛存在多个类别，无法确定%s评分规则", level)
                return None
            _, _, competition = max(
                candidates,
                key=lambda item: (item[1], item[2].standard_name),
            )
            competition_name = re.sub(
                r"[（(][^）)]*[）)]?",
                "",
                competition.standard_name,
            ).strip()
            matched_list_level = competition.level
        else:
            logger.info(
                "识别到竞赛名称，但证书赛段%s与名单级别不一致，降级到 RAG/LLM",
                level,
            )
            return None

        score_key = f"{level}{award}"
        score = COMPETITION_SCORE_MAP.get(competition.competition_type, {}).get(score_key)
        if score is None:
            logger.info(
                "竞赛已识别，但%s类%s没有自动评分规则，降级到 RAG/LLM",
                competition.competition_type,
                score_key,
            )
            return None

        if matched_list_level == level:
            rule_text = (
                f"《学科竞赛名称列表》：{competition.standard_name}属于"
                f"{competition.competition_type}类、{competition.level}；"
                f"综测规则：{competition.competition_type}类{score_key}加{score}分。"
            )
        else:
            rule_text = (
                f"《学科竞赛名称列表》确认“{competition_name}”属于"
                f"{competition.competition_type}类学科竞赛；证书实际赛段为{level}，"
                f"综测规则：{competition.competition_type}类{score_key}加{score}分。"
            )
        explanation = (
            f"精确匹配到“{competition_name}”，证书标明“{level}、{award}”，"
            f"按{competition.competition_type}类学科竞赛规则计{score}分。"
        )
        matched_rule = {
            "id": "competition-exact-rule",
            "category": "学科竞赛",
            "content": rule_text,
            "metadata": {
                "standard_name": competition_name,
                "competition_type": competition.competition_type,
                "level": level,
                "award_level": award,
                "score": score,
                "source": "05、学科竞赛名称列表.xlsx",
                "list_reference": competition.standard_name,
            },
        }

        logger.info(
            "竞赛规则精确评分: %s, %s, %s, %s分",
            competition_name,
            level,
            award,
            score,
        )
        return {
            "category": "A",
            "score": float(score),
            "rules": rule_text,
            "confidence": 1.0,
            "explanation": explanation,
            "certificate_text": certificate_text,
            "calculated_at": datetime.now().isoformat(),
            "used_rag": False,
            "retrieved_rules": [matched_rule],
            "scoring_method": "deterministic_competition_rule",
            "competition": matched_rule["metadata"],
        }
    
    def calculate_score(self, certificate_text: str, student_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """计算证书加分（新接口）
        
        Args:
            certificate_text: 证书文本内容
            student_info: 学生信息（可选）
            
        Returns:
            计算结果字典，包含检索到的规则列表
        """
        try:
            competition_result = self._calculate_competition_score(certificate_text)
            if competition_result is not None:
                return competition_result

            rules_text, rules_list = self._retrieve_rules(certificate_text)
            
            if rules_text:
                calculation_prompt = f"""
请根据以下证书信息和相关规则计算加分：

证书内容: {certificate_text}
学生信息: {student_info or '无'}

相关规则：
{rules_text}

【重要】请严格按照以下综测加分标准计算分数：

A类竞赛（学科竞赛）加分标准：
- 国家级：特等奖40分，一等奖30分，二等奖25分，三等奖20分
- 省部级：特等奖25分，一等奖20分，二等奖15分，三等奖10分
- 市级：特等奖15分，一等奖12分，二等奖10分，三等奖8分
- 校级：一等奖8分，二等奖6分，三等奖4分

C类证书（社会活动等）加分标准：
- 国家级荣誉：10分
- 省级荣誉：8分
- 市级荣誉：6分
- 校级荣誉：5分

请提供以下信息，并以JSON格式返回：
{{
    "category": "A或C",
    "score": 证书加分值 (必须为0-40之间的具体数字),
    "rules": "匹配的规则条文",
    "confidence": 匹配置信度 (0.0-1.0),
    "explanation": "加分说明（包含级别和奖项等级的判断依据）"
}}
"""
                logger.info(f"证书加分计算使用RAG增强，检索到{len(rules_list)}条规则")
            else:
                calculation_prompt = f"""
请根据以下证书信息计算加分：

证书内容: {certificate_text}
学生信息: {student_info or '无'}

请提供以下信息，并以JSON格式返回：
{{
    "category": "证书类别",
    "score": 证书加分值 (0-10分),
    "rules": "匹配的规则条文",
    "confidence": 匹配置信度 (0.0-1.0),
    "explanation": "加分说明"
}}
"""
                logger.warning("证书加分计算未使用RAG，直接计算")
            
            response = self.llm_manager.generate(calculation_prompt)

            category = "其他"
            score = 5.0
            rules_matched = "根据证书内容进行评估"
            confidence = 0.8
            explanation = response

            try:
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                if json_match:
                    result_data = json.loads(json_match.group())
                    category = result_data.get("category", category)
                    raw_score = float(result_data.get("score", score))

                    # 分数范围校验：根据综测规则，A类竞赛最高40分（国家级特等奖）
                    # 合理范围：0-40分
                    MAX_VALID_SCORE = 40.0
                    if raw_score > MAX_VALID_SCORE:
                        logger.warning(f"LLM返回分数{raw_score}超出合理范围(0-{MAX_VALID_SCORE})，进行截断")
                        score = MAX_VALID_SCORE
                    elif raw_score < 0:
                        logger.warning(f"LLM返回负分数{raw_score}，修正为0")
                        score = 0.0
                    else:
                        score = raw_score

                    rules_matched = result_data.get("rules", rules_matched)
                    confidence = float(result_data.get("confidence", confidence))
                    explanation = result_data.get("explanation", explanation)
            except Exception as e:
                logger.warning(f"解析LLM响应失败: {e}")
            
            return {
                "category": category,
                "score": score,
                "rules": rules_matched,
                "confidence": confidence,
                "explanation": explanation,
                "certificate_text": certificate_text,
                "calculated_at": datetime.now().isoformat(),
                "used_rag": bool(rules_text),
                "retrieved_rules": rules_list
            }
            
        except Exception as e:
            logger.error(f"证书加分计算失败: {str(e)}")
            raise
    
    def calculate_points(self, student_id: str, certificate_type: str, 
                        certificate_level: str, certificate_name: str, 
                        issue_date: str, certificate_file: Optional[str] = None) -> Dict[str, Any]:
        """计算证书加分
        
        Args:
            student_id: 学生ID
            certificate_type: 证书类型
            certificate_level: 证书级别
            certificate_name: 证书名称
            issue_date: 颁发日期
            certificate_file: 证书文件（可选）
            
        Returns:
            计算结果字典
        """
        try:
            query = f"{certificate_name} {certificate_type} {certificate_level}"
            rules = self._retrieve_rules(query)
            
            if rules:
                calculation_prompt = f"""
请根据以下证书信息和相关规则计算加分：

证书名称: {certificate_name}
证书类型: {certificate_type}
证书级别: {certificate_level}
颁发日期: {issue_date}

相关规则：
{rules}

请提供以下信息，并以JSON格式返回：
{{
    "points": 证书加分值 (0-10分),
    "reason": "加分理由",
    "rarity": "证书稀有度评估",
    "recognition": "行业认可度评估",
    "job_help": "对求职的帮助程度"
}}
"""
                logger.info(f"证书加分计算使用RAG增强，检索到{len(rules)}字符规则")
            else:
                calculation_prompt = f"""
请根据以下证书信息计算加分：

证书名称: {certificate_name}
证书类型: {certificate_type}
证书级别: {certificate_level}
颁发日期: {issue_date}

请提供以下信息，并以JSON格式返回：
{{
    "points": 证书加分值 (0-10分),
    "reason": "加分理由",
    "rarity": "证书稀有度评估",
    "recognition": "行业认可度评估",
    "job_help": "对求职的帮助程度"
}}
"""
                logger.warning("证书加分计算未使用RAG，直接计算")
            
            response = self.llm_manager.generate(calculation_prompt)
            
            points = 5
            try:
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                if json_match:
                    result_data = json.loads(json_match.group())
                    points = result_data.get("points", 5)
            except Exception as e:
                logger.warning(f"解析LLM响应失败: {e}")
            
            return {
                "student_id": student_id,
                "certificate_type": certificate_type,
                "certificate_level": certificate_level,
                "certificate_name": certificate_name,
                "issue_date": issue_date,
                "points": points,
                "analysis": response,
                "calculated_at": datetime.now().isoformat(),
                "used_rag": bool(rules)
            }
            
        except Exception as e:
            logger.error(f"证书加分计算失败: {str(e)}")
            raise
    
    def analyze_certificate(self, certificate_type: str, certificate_level: str,
                           certificate_name: str, issue_date: str) -> Dict[str, Any]:
        """分析证书
        
        Args:
            certificate_type: 证书类型
            certificate_level: 证书级别
            certificate_name: 证书名称
            issue_date: 颁发日期
            
        Returns:
            分析结果字典
        """
        try:
            query = f"{certificate_name} {certificate_type} {certificate_level}"
            rules = self._retrieve_rules(query)
            
            if rules:
                analysis_prompt = f"""
请分析以下证书信息：

证书名称: {certificate_name}
证书类型: {certificate_type}
证书级别: {certificate_level}
颁发日期: {issue_date}

相关规则：
{rules}

请提供以下分析：
1. 证书价值评估
2. 适用行业和岗位
3. 获取难度
4. 职业发展帮助
5. 建议和备注
"""
                logger.info(f"证书分析使用RAG增强，检索到{len(rules)}字符规则")
            else:
                analysis_prompt = f"""
请分析以下证书信息：

证书名称: {certificate_name}
证书类型: {certificate_type}
证书级别: {certificate_level}
颁发日期: {issue_date}

请提供以下分析：
1. 证书价值评估
2. 适用行业和岗位
3. 获取难度
4. 职业发展帮助
5. 建议和备注
"""
                logger.warning("证书分析未使用RAG，直接分析")
            
            response = self.llm_manager.generate(analysis_prompt)
            
            return {
                "certificate_name": certificate_name,
                "certificate_type": certificate_type,
                "certificate_level": certificate_level,
                "analysis": response,
                "timestamp": datetime.now().isoformat(),
                "used_rag": bool(rules)
            }
            
        except Exception as e:
            logger.error(f"证书分析失败: {str(e)}")
            raise
